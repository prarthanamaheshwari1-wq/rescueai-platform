import math
import signal
import time

from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import LaserScan
from std_msgs.msg import Int32

try:
    from rclpy._rclpy_pybind11 import RCLError
except ImportError:  # pragma: no cover
    RCLError = RuntimeError

try:
    from rclpy.signals import SignalHandlerOptions
except ImportError:  # older ROS 2 distros
    SignalHandlerOptions = None


class AutoPatrolNode(Node):
    """Autonomous patrol with LiDAR avoidance, odometry stall recovery, and GUI key override."""

    TELEOP_KEYS = {73, 105, 44, 74, 106, 76, 108, 75, 107}  # I/i, ',', J/j, L/l, K/k
    RESUME_AUTO_KEYS = {80, 112}  # 'P', 'p' to resume auto patrol

    def __init__(self):
        super().__init__('auto_patrol')

        # --- Speeds (increased) -------------------------------------------
        self.declare_parameter('enabled', True)
        self.declare_parameter('forward_speed', 0.32)  # was 0.18
        self.declare_parameter('reverse_speed', -0.20)  # was -0.14
        self.declare_parameter('turn_speed', 0.80)  # was 0.50
        self.declare_parameter(
            'steer_speed_factor', 0.5
        )  # fraction of forward_speed used while arcing
        # --- Geometry / distances (scaled up for the higher speed) ---------
        self.declare_parameter('front_half_angle_deg', 32.0)
        self.declare_parameter('side_min_angle_deg', 32.0)
        self.declare_parameter('side_max_angle_deg', 95.0)
        self.declare_parameter('front_clear_distance', 1.10)  # was 0.85
        self.declare_parameter('emergency_stop_distance', 0.70)  # was 0.58
        self.declare_parameter('stuck_distance', 0.45)  # was 0.42
        # --- Timing --------------------------------------------------------
        self.declare_parameter('stall_timeout_sec', 1.4)
        self.declare_parameter('backup_duration_sec', 1.1)
        self.declare_parameter('turn_commit_sec', 1.4)
        self.declare_parameter('scan_timeout_sec', 0.6)  # was 1.0 (faster robot, tighter watchdog)
        self.declare_parameter('control_rate_hz', 20.0)  # was 10.0

        self.enabled = bool(self.get_parameter('enabled').value)
        self.forward_speed = float(self.get_parameter('forward_speed').value)
        self.reverse_speed = -abs(float(self.get_parameter('reverse_speed').value))
        self.turn_speed = float(self.get_parameter('turn_speed').value)
        self.steer_speed_factor = min(
            1.0, max(0.0, float(self.get_parameter('steer_speed_factor').value))
        )
        self.front_half_rad = math.radians(float(self.get_parameter('front_half_angle_deg').value))
        self.side_min_rad = math.radians(float(self.get_parameter('side_min_angle_deg').value))
        self.side_max_rad = math.radians(float(self.get_parameter('side_max_angle_deg').value))
        self.front_clear_dist = float(self.get_parameter('front_clear_distance').value)
        self.emergency_stop_dist = float(self.get_parameter('emergency_stop_distance').value)
        self.stuck_dist = float(self.get_parameter('stuck_distance').value)
        self.stall_timeout_sec = max(0.5, float(self.get_parameter('stall_timeout_sec').value))
        self.backup_duration_sec = max(0.3, float(self.get_parameter('backup_duration_sec').value))
        self.turn_commit_sec = max(0.3, float(self.get_parameter('turn_commit_sec').value))
        self.scan_timeout_sec = max(0.1, float(self.get_parameter('scan_timeout_sec').value))
        control_rate_hz = max(1.0, float(self.get_parameter('control_rate_hz').value))

        # Make sure the clear distance is always larger than the emergency distance
        if self.front_clear_dist <= self.emergency_stop_dist:
            self.get_logger().warn(
                'front_clear_distance <= emergency_stop_distance; adjusting front_clear_distance.'
            )
            self.front_clear_dist = self.emergency_stop_dist + 0.3

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel_raw', 10)
        self.scan_sub = self.create_subscription(
            LaserScan, '/scan', self.scan_callback, qos_profile_sensor_data
        )
        self.odom_sub = self.create_subscription(Odometry, '/odom', self.odom_callback, 10)
        self.key_sub = self.create_subscription(Int32, '/keyboard/keypress', self.key_callback, 10)

        self.latest_front_min = None
        self.latest_left_clear = None
        self.latest_right_clear = None
        self.latest_left_min = None
        self.latest_right_min = None
        self.last_scan_time = None

        self.odom_pos = None
        self.last_odom_time = None
        self.forward_progress_pos = None
        self.forward_progress_time = None

        self.manual_override = False
        self.last_state = None
        self.turn_dir = None
        self.turn_until_mono = 0.0
        self.backup_until_mono = 0.0
        self.recovery_turn_until_mono = 0.0  # in-place rotation that follows a backup
        self.stuck_cycles = 0

        self.timer = self.create_timer(1.0 / control_rate_hz, self.control_loop)
        self.get_logger().info(
            'auto_patrol ready (press K/I/,/J/L in Key Publisher for manual override, '
            'P to resume auto patrol)'
        )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def publish_stop(self):
        if rclpy.ok():
            try:
                self.cmd_pub.publish(Twist())
            except Exception:
                pass

    def _publish_cmd(self, linear=0.0, angular=0.0):
        cmd = Twist()
        cmd.linear.x = float(linear)
        cmd.angular.z = float(angular)
        self.cmd_pub.publish(cmd)

    @staticmethod
    def _clean_range(r, r_min, r_max):
        if r is None:
            return None
        try:
            val = float(r)
        except (TypeError, ValueError):
            return None
        if math.isnan(val):
            return None

        lower = r_min if (r_min is not None and math.isfinite(r_min) and r_min > 0.0) else 0.01
        upper = r_max if (r_max is not None and math.isfinite(r_max) and r_max > lower) else 50.0

        if math.isinf(val):
            return upper if val > 0.0 else None
        if val < lower or val > upper:
            return None
        return val

    @staticmethod
    def _percentile_25(values):
        if not values:
            return None
        s = sorted(values)
        return s[len(s) // 4]

    def _log_state(self, state_key, message, warn=False):
        if state_key != self.last_state:
            self.last_state = state_key
            if warn:
                self.get_logger().warn(message)
            else:
                self.get_logger().info(message)

    def _clear_recovery_state(self):
        self.backup_until_mono = 0.0
        self.recovery_turn_until_mono = 0.0
        self.turn_dir = None
        self.stuck_cycles = 0
        self._reset_forward_stall_watch()

    def _start_recovery(self, now_mono, left_d, right_d):
        """Back up, then rotate in place toward the clearer side."""
        self._reset_forward_stall_watch()
        self.stuck_cycles = 0
        self.backup_until_mono = now_mono + self.backup_duration_sec
        self.recovery_turn_until_mono = self.backup_until_mono + self.turn_commit_sec
        self.turn_dir = 1 if left_d >= right_d else -1
        self.turn_until_mono = self.recovery_turn_until_mono

    # ------------------------------------------------------------------ #
    # Callbacks
    # ------------------------------------------------------------------ #
    def key_callback(self, msg: Int32):
        key = int(msg.data)
        if key in self.TELEOP_KEYS:
            if not self.manual_override:
                self.manual_override = True
                self._clear_recovery_state()
                self.get_logger().info(
                    'Manual key pressed -> auto_patrol paused (press P to resume auto patrol)'
                )
        elif key in self.RESUME_AUTO_KEYS:
            if self.manual_override:
                self.manual_override = False
                self._clear_recovery_state()
                self.get_logger().info('P pressed -> auto_patrol resumed')

    def odom_callback(self, msg: Odometry):
        p = msg.pose.pose.position
        self.odom_pos = (float(p.x), float(p.y))
        self.last_odom_time = time.monotonic()

    def scan_callback(self, msg: LaserScan):
        if not msg.ranges or not math.isfinite(msg.angle_increment) or msg.angle_increment == 0.0:
            return

        front_vals, left_vals, right_vals = [], [], []
        angle = float(msg.angle_min)
        inc = float(msg.angle_increment)

        for raw_r in msg.ranges:
            norm_ang = math.atan2(math.sin(angle), math.cos(angle))
            val = self._clean_range(raw_r, msg.range_min, msg.range_max)
            if val is not None:
                if abs(norm_ang) <= self.front_half_rad:
                    front_vals.append(val)
                elif self.side_min_rad < norm_ang <= self.side_max_rad:
                    left_vals.append(val)
                elif -self.side_max_rad <= norm_ang < -self.side_min_rad:
                    right_vals.append(val)
            angle += inc

        self.latest_front_min = min(front_vals) if front_vals else None
        self.latest_left_min = min(left_vals) if left_vals else None
        self.latest_right_min = min(right_vals) if right_vals else None
        self.latest_left_clear = self._percentile_25(left_vals)
        self.latest_right_clear = self._percentile_25(right_vals)
        self.last_scan_time = time.monotonic()

    # ------------------------------------------------------------------ #
    # Decision logic
    # ------------------------------------------------------------------ #
    def _pick_turn_dir(self, left_d, right_d, now_mono):
        """Choose a turn direction and commit to it for turn_commit_sec (prevents dithering)."""
        if self.turn_dir is None or now_mono >= self.turn_until_mono:
            if left_d - right_d > 0.08:
                self.turn_dir = 1
            elif right_d - left_d > 0.08:
                self.turn_dir = -1
            else:
                # Nearly equal clearance: keep the previous direction instead of flipping
                self.turn_dir = self.turn_dir if self.turn_dir is not None else 1
            self.turn_until_mono = now_mono + self.turn_commit_sec
        return self.turn_dir

    def _reset_forward_stall_watch(self):
        self.forward_progress_pos = None
        self.forward_progress_time = None

    def _check_forward_stall(self, now_mono):
        if self.odom_pos is None or self.last_odom_time is None:
            return False
        if now_mono - self.last_odom_time > 1.0:
            return False

        if self.forward_progress_pos is None or self.forward_progress_time is None:
            self.forward_progress_pos = self.odom_pos
            self.forward_progress_time = now_mono
            return False

        dx = self.odom_pos[0] - self.forward_progress_pos[0]
        dy = self.odom_pos[1] - self.forward_progress_pos[1]
        moved = math.hypot(dx, dy)

        if moved >= 0.04:
            self.forward_progress_pos = self.odom_pos
            self.forward_progress_time = now_mono
            return False

        return (now_mono - self.forward_progress_time) >= self.stall_timeout_sec

    def control_loop(self):
        self.enabled = bool(self.get_parameter('enabled').value)
        if not self.enabled or self.manual_override:
            self._reset_forward_stall_watch()
            self._log_state('paused', 'auto_patrol yielded to manual control.')
            return

        now_mono = time.monotonic()

        if self.last_scan_time is None or (now_mono - self.last_scan_time) > self.scan_timeout_sec:
            self.publish_stop()
            self._reset_forward_stall_watch()
            self._log_state('no_scan', 'Waiting for fresh /scan data; holding stop.', warn=True)
            return

        if self.latest_front_min is None:
            self.publish_stop()
            self._reset_forward_stall_watch()
            self._log_state('no_front', 'No valid front LiDAR rays; stopping safely.', warn=True)
            return

        front_d = self.latest_front_min
        left_d = self.latest_left_clear if self.latest_left_clear is not None else 0.0
        right_d = self.latest_right_clear if self.latest_right_clear is not None else 0.0
        left_min = self.latest_left_min if self.latest_left_min is not None else 0.0
        right_min = self.latest_right_min if self.latest_right_min is not None else 0.0

        # 1) Recovery phase A: reverse
        if now_mono < self.backup_until_mono:
            self._reset_forward_stall_watch()
            self._publish_cmd(linear=self.reverse_speed)
            self._log_state(
                'reversing_recovery',
                'Reversing to clear obstacle before turning...',
                warn=True,
            )
            return

        # 2) Recovery phase B: rotate in place away from the obstacle
        if now_mono < self.recovery_turn_until_mono and self.turn_dir is not None:
            self._reset_forward_stall_watch()
            self._publish_cmd(angular=self.turn_speed * self.turn_dir)
            self._log_state(
                'recovery_turn',
                'Backup done -> rotating away from obstacle',
            )
            return

        # 3) Odometry stall detection (low obstacle / wheel slip)
        if self._check_forward_stall(now_mono):
            self._start_recovery(now_mono, left_d, right_d)
            self._publish_cmd(linear=self.reverse_speed)
            self._log_state(
                'stall_recovery',
                'Low obstacle / wheel stall detected on /odom -> backing up & turning away',
                warn=True,
            )
            return

        # 4) Boxed in at front and sides
        if front_d < self.stuck_dist and max(left_min, right_min) < self.stuck_dist:
            self.stuck_cycles += 1
            # Scale with control rate so the delay stays ~0.15 s regardless of loop frequency
            if self.stuck_cycles >= 3:
                self._start_recovery(now_mono, left_d, right_d)
                self._publish_cmd(linear=self.reverse_speed)
                self._log_state(
                    'start_backup',
                    'Boxed in on front & sides -> backing up',
                    warn=True,
                )
                return
        else:
            self.stuck_cycles = 0

        # 5) Emergency: obstacle very close -> rotate in place
        if front_d < self.emergency_stop_dist:
            self._reset_forward_stall_watch()
            direction = self._pick_turn_dir(left_d, right_d, now_mono)
            self._publish_cmd(angular=self.turn_speed * direction)
            side_name = 'LEFT' if direction > 0 else 'RIGHT'
            self._log_state(
                f'avoid_turn_{side_name}',
                f'Obstacle at F={front_d:.2f}m -> rotating {side_name} '
                f'(L={left_d:.2f}m, R={right_d:.2f}m)',
                warn=True,
            )
            return

        # 6) Clearance narrowing -> slow down proportionally and arc away
        if front_d < self.front_clear_dist:
            self._reset_forward_stall_watch()
            direction = self._pick_turn_dir(left_d, right_d, now_mono)
            span = max(1e-3, self.front_clear_dist - self.emergency_stop_dist)
            ratio = min(1.0, max(0.0, (front_d - self.emergency_stop_dist) / span))
            linear = self.forward_speed * self.steer_speed_factor * ratio
            self._publish_cmd(linear=linear, angular=self.turn_speed * direction)
            side_name = 'LEFT' if direction > 0 else 'RIGHT'
            self._log_state(
                f'steer_{side_name}',
                f'Clearance narrowing (F={front_d:.2f}m) -> turning {side_name}',
            )
            return

        # 7) Path clear -> full speed ahead
        if now_mono >= self.turn_until_mono:
            self.turn_dir = None
        self._publish_cmd(linear=self.forward_speed)
        self._log_state(
            'patrol_forward',
            f'Path clear (F={front_d:.2f}m, L={left_d:.2f}m, R={right_d:.2f}m) -> moving forward',
        )


def _raise_keyboard_interrupt(signum, frame):
    raise KeyboardInterrupt


def main(args=None):
    if SignalHandlerOptions is not None:
        rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    else:
        rclpy.init(args=args)
    signal.signal(signal.SIGINT, _raise_keyboard_interrupt)
    signal.signal(signal.SIGTERM, _raise_keyboard_interrupt)

    node = AutoPatrolNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException, RCLError):
        pass
    finally:
        # Publish stop a few times so it actually reaches the base before shutdown
        for _ in range(3):
            node.publish_stop()
            time.sleep(0.03)
        try:
            node.destroy_node()
        except Exception:
            pass
        if rclpy.ok():
            try:
                rclpy.shutdown()
            except Exception:
                pass


if __name__ == '__main__':
    main()
