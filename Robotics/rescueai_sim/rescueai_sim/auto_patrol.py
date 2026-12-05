import math
import rclpy
from rclpy._rclpy_pybind11 import RCLError
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan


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
        self.last_scan_time = None
        self.last_state = None

        self.timer = self.create_timer(1.0 / control_rate_hz, self.control_loop)
        self.get_logger().info(
            f'auto_patrol started (clear>={self.front_clear_dist:.2f}m, e-stop<{self.emergency_stop_dist:.2f}m)'
        )

    def publish_stop(self):
        if rclpy.ok():
            try:
                self.cmd_pub.publish(Twist())
            except Exception:
                pass

    def _valid_range(self, r, r_min, r_max):
        if r is None:
            return None
        try:
            val = float(r)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(val):
            return None
        lower = r_min if (r_min is not None and math.isfinite(r_min) and r_min > 0.0) else 0.01
        upper = r_max if (r_max is not None and math.isfinite(r_max) and r_max > lower) else 50.0
        if val < lower or val > upper:
            return None
        return val

    def scan_callback(self, msg: LaserScan):
        if not msg.ranges or msg.angle_increment == 0.0:
            return

        front_vals = []
        left_vals = []
        right_vals = []

        angle = float(msg.angle_min)
        inc = float(msg.angle_increment)

        for raw_r in msg.ranges:
            norm_ang = math.atan2(math.sin(angle), math.cos(angle))
            val = self._valid_range(raw_r, msg.range_min, msg.range_max)
            if val is not None:
                if abs(norm_ang) <= self.front_half_rad:
                    front_vals.append(val)
                elif self.side_min_rad < norm_ang <= self.side_max_rad:
                    # Positive angle in ROS REP-103 is to the left (+Z yaw)
                    left_vals.append(val)
                elif -self.side_max_rad <= norm_ang < -self.side_min_rad:
                    # Negative angle in ROS REP-103 is to the right (-Z yaw)
                    right_vals.append(val)
            angle += inc

        self.latest_front_min = min(front_vals) if front_vals else None
        # Use 25th percentile / near-clearance average so single-ray noise doesn't cause erratic spins
        if left_vals:
            left_sorted = sorted(left_vals)
            idx = max(0, len(left_sorted) // 4)
            self.latest_left_clear = left_sorted[idx]
        else:
            self.latest_left_clear = None

        if right_vals:
            right_sorted = sorted(right_vals)
            idx = max(0, len(right_sorted) // 4)
            self.latest_right_clear = right_sorted[idx]
        else:
            self.latest_right_clear = None

        self.last_scan_time = self.get_clock().now()

    def _log_state(self, state_key, message, warn=False):
        if state_key != self.last_state:
            self.last_state = state_key
            if warn:
                self.get_logger().warn(message)
            else:
                self.get_logger().info(message)

    def control_loop(self):
        # Safety check: if no recent valid scan data is available, stop safely
        if self.last_scan_time is None:
            self.publish_stop()
            self._log_state('no_scan', 'Waiting for valid /scan data; holding stop.', warn=True)
            return

        age_sec = (self.get_clock().now() - self.last_scan_time).nanoseconds / 1e9
        if age_sec > self.scan_timeout_sec:
            self.publish_stop()
            self._log_state('stale_scan', f'/scan stale ({age_sec:.2f}s); stopping safely.', warn=True)
            return

        # If front has no valid readings at all, stop cautiously
        if self.latest_front_min is None:
            self.publish_stop()
            self._log_state('no_front', 'No valid front LiDAR rays; stopping safely.', warn=True)
            return

        front_d = self.latest_front_min
        left_d = self.latest_left_clear if self.latest_left_clear is not None else 0.0
        right_d = self.latest_right_clear if self.latest_right_clear is not None else 0.0

        # 1. Emergency stop when an obstacle is dangerously close
        if front_d < self.emergency_stop_dist:
            self.publish_stop()
            self._log_state(
                'estop',
                f'EMERGENCY STOP: front={front_d:.2f}m < {self.emergency_stop_dist:.2f}m (L={left_d:.2f}m, R={right_d:.2f}m)',
                warn=True,
            )
            return

        # 2. Obstacle ahead: compare left vs right clearance and turn smoothly toward safer side
        if front_d < self.front_clear_dist:
            turn_left = left_d >= right_d
            cmd = Twist()
            # Gentle forward creep or zero forward speed depending on how close obstacle is
            cmd.linear.x = 0.05 if front_d > (self.emergency_stop_dist + 0.12) else 0.0
            cmd.angular.z = self.turn_speed if turn_left else -self.turn_speed
            self.cmd_pub.publish(cmd)
            direction = 'LEFT' if turn_left else 'RIGHT'
            self._log_state(
                f'turn_{direction}',
                f'Obstacle at {front_d:.2f}m -> turning {direction} (L={left_d:.2f}m vs R={right_d:.2f}m)',
            )
            return

        # 3. Path is clear: patrol forward
        cmd = Twist()
        cmd.linear.x = self.forward_speed
        cmd.angular.z = 0.0
        self.cmd_pub.publish(cmd)
        self._log_state('patrol_fwd', f'Path clear (front={front_d:.2f}m); patrolling forward.')


def main(args=None):
    rclpy.init(args=args)
    node = AutoPatrolNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException, RCLError):
        pass
    finally:
        node.publish_stop()
        if rclpy.ok():
            node.destroy_node()
            rclpy.shutdown()


if __name__ == '__main__':
    main()
