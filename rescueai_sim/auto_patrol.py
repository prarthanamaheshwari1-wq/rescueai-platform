import math
import signal
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan

try:
    from rclpy._rclpy_pybind11 import RCLError
except ImportError:  # pragma: no cover
    RCLError = RuntimeError

try:
    from rclpy.signals import SignalHandlerOptions
except ImportError:  # older ROS 2 distros
    SignalHandlerOptions = None


class AutoPatrolNode(Node):
    def __init__(self):
        super().__init__('auto_patrol')

        # Configurable navigation and safety parameters
        self.declare_parameter('forward_speed', 0.20)
        self.declare_parameter('turn_speed', 0.45)
        self.declare_parameter('front_half_angle_deg', 30.0)
        self.declare_parameter('side_min_angle_deg', 30.0)
        self.declare_parameter('side_max_angle_deg', 95.0)
        self.declare_parameter('front_clear_distance', 0.85)
        # Must be larger than safe_stop's stop_distance (0.45) so that
        # this node reacts first and safe_stop stays a last-resort layer.
        self.declare_parameter('emergency_stop_distance', 0.55)
        self.declare_parameter('scan_timeout_sec', 1.0)
        self.declare_parameter('control_rate_hz', 10.0)

        self.forward_speed = float(self.get_parameter('forward_speed').value)
        self.turn_speed = float(self.get_parameter('turn_speed').value)
        self.front_half_rad = math.radians(float(self.get_parameter('front_half_angle_deg').value))
        self.side_min_rad = math.radians(float(self.get_parameter('side_min_angle_deg').value))
        self.side_max_rad = math.radians(float(self.get_parameter('side_max_angle_deg').value))
        self.front_clear_dist = float(self.get_parameter('front_clear_distance').value)
        self.emergency_stop_dist = float(self.get_parameter('emergency_stop_distance').value)
        self.scan_timeout_sec = float(self.get_parameter('scan_timeout_sec').value)
        control_rate_hz = max(1.0, float(self.get_parameter('control_rate_hz').value))

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel_raw', 10)
        self.scan_sub = self.create_subscription(
            LaserScan,
            '/scan',
            self.scan_callback,
            qos_profile_sensor_data,
        )

        self.latest_front_min = None
        self.latest_left_clear = None
        self.latest_right_clear = None
        self.last_scan_time = None      # time.monotonic() of last scan
        self.last_state = None
        self.turn_dir = None            # +1 left, -1 right, None = not turning

        self.timer = self.create_timer(1.0 / control_rate_hz, self.control_loop)
        self.get_logger().info(
            f'auto_patrol started (clear>={self.front_clear_dist:.2f}m, '
            f'e-stop<{self.emergency_stop_dist:.2f}m)'
        )

    # ------------------------------------------------------------------ utils
    def publish_stop(self):
        if rclpy.ok():
            try:
                self.cmd_pub.publish(Twist())
            except Exception:
                pass

    @staticmethod
    def _clean_range(r, r_min, r_max):
        """Return a usable distance or None.

        +inf  -> nothing detected within range -> treated as r_max (clear)
        NaN, -inf, out-of-range -> invalid -> None
        """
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

    # --------------------------------------------------------------- callbacks
    def scan_callback(self, msg: LaserScan):
        if (not msg.ranges
                or not math.isfinite(msg.angle_increment)
                or msg.angle_increment == 0.0):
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
                    # REP-103: positive angle = left (+Z yaw)
                    left_vals.append(val)
                elif -self.side_max_rad <= norm_ang < -self.side_min_rad:
                    # REP-103: negative angle = right (-Z yaw)
                    right_vals.append(val)
            angle += inc

        self.latest_front_min = min(front_vals) if front_vals else None
        # 25th percentile so single-ray noise doesn't cause erratic spins
        self.latest_left_clear = self._percentile_25(left_vals)
        self.latest_right_clear = self._percentile_25(right_vals)
        self.last_scan_time = time.monotonic()

    def _pick_turn_dir(self, left_d, right_d):
        """Choose a turn direction once and keep it until the path is clear
        (hysteresis, avoids left/right oscillation)."""
        if self.turn_dir is None:
            self.turn_dir = 1 if left_d >= right_d else -1
        return self.turn_dir

    def control_loop(self):
        # Safety: no recent scan -> stop
        if self.last_scan_time is None:
            self.publish_stop()
            self._log_state('no_scan', 'Waiting for valid /scan data; holding stop.', warn=True)
            return

        age_sec = time.monotonic() - self.last_scan_time
        if age_sec > self.scan_timeout_sec:
            self.publish_stop()
            self.turn_dir = None
            self._log_state('stale_scan', f'/scan stale ({age_sec:.2f}s); stopping safely.', warn=True)
            return

        if self.latest_front_min is None:
            self.publish_stop()
            self.turn_dir = None
            self._log_state('no_front', 'No valid front LiDAR rays; stopping safely.', warn=True)
            return

        front_d = self.latest_front_min
        left_d = self.latest_left_clear if self.latest_left_clear is not None else 0.0
        right_d = self.latest_right_clear if self.latest_right_clear is not None else 0.0

        # 1. Very close: do NOT drive forward, rotate in place toward the freer side
        if front_d < self.emergency_stop_dist:
            direction = self._pick_turn_dir(left_d, right_d)
            cmd = Twist()
            cmd.linear.x = 0.0
            cmd.angular.z = self.turn_speed * direction
            self.cmd_pub.publish(cmd)
            name = 'LEFT' if direction > 0 else 'RIGHT'
            self._log_state(
                f'estop_turn_{name}',
                f'TOO CLOSE: front={front_d:.2f}m < {self.emergency_stop_dist:.2f}m '
                f'-> rotating {name} in place (L={left_d:.2f}m, R={right_d:.2f}m)',
                warn=True,
            )
            return

        # 2. Obstacle ahead: turn toward the safer side, small creep if there is room
        if front_d < self.front_clear_dist:
            direction = self._pick_turn_dir(left_d, right_d)
            cmd = Twist()
            cmd.linear.x = 0.05 if front_d > (self.emergency_stop_dist + 0.12) else 0.0
            cmd.angular.z = self.turn_speed * direction
            self.cmd_pub.publish(cmd)
            name = 'LEFT' if direction > 0 else 'RIGHT'
            self._log_state(
                f'turn_{name}',
                f'Obstacle at {front_d:.2f}m -> turning {name} (L={left_d:.2f}m vs R={right_d:.2f}m)',
            )
            return

        # 3. Path clear: patrol forward
        self.turn_dir = None
        cmd = Twist()
        cmd.linear.x = self.forward_speed
        cmd.angular.z = 0.0
        self.cmd_pub.publish(cmd)
        self._log_state('patrol_fwd', f'Path clear (front={front_d:.2f}m); patrolling forward.')


def _raise_keyboard_interrupt(signum, frame):
    raise KeyboardInterrupt


def main(args=None):
    # Let us handle Ctrl-C ourselves so the context is still valid
    # when we publish the final stop command in `finally`.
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
        node.publish_stop()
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
