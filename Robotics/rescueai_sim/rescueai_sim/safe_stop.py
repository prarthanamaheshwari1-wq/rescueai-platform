import math
import signal
import rclpy
from rclpy._rclpy_pybind11 import RCLError
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan


class SafeStopNode(Node):
    def __init__(self):
        super().__init__('safe_stop')
        self.declare_parameter('stop_distance', 0.60)
        self.declare_parameter('front_half_angle_deg', 30.0)
        self.declare_parameter('override_rate_hz', 50.0)

        self.stop_distance = float(self.get_parameter('stop_distance').value)
        self.front_half_rad = math.radians(float(self.get_parameter('front_half_angle_deg').value))
        override_rate_hz = max(10.0, float(self.get_parameter('override_rate_hz').value))

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.scan_sub = self.create_subscription(
            LaserScan,
            '/scan',
            self.scan_callback,
            qos_profile_sensor_data,
        )
        self.cmd_sub = self.create_subscription(
            Twist,
            '/cmd_vel_raw',
            self.cmd_arbitration_callback,
            10,
        )

        self.estop_active = False
        self.last_logged_estop = False
        self.last_override_warn_ns = 0
        self.override_timer = self.create_timer(1.0 / override_rate_hz, self.override_loop)
        self.get_logger().info(
            f'safe_stop started (threshold < {self.stop_distance:.2f} m, arbitration @ {override_rate_hz:.0f} Hz)'
        )

    def publish_stop(self):
        if not rclpy.ok():
            return
        try:
            self.cmd_pub.publish(Twist())
        except Exception:
            pass

    def override_loop(self):
        if self.estop_active:
            self.publish_stop()

    def cmd_arbitration_callback(self, msg: Twist):
        is_nonzero = (
            abs(msg.linear.x) > 1e-4
            or abs(msg.linear.y) > 1e-4
            or abs(msg.angular.z) > 1e-4
        )
        if self.estop_active:
            if is_nonzero:
                self.publish_stop()
                now_ns = self.get_clock().now().nanoseconds
                if now_ns - self.last_override_warn_ns > int(1.0 * 1e9):
                    self.last_override_warn_ns = now_ns
                    self.get_logger().warn(
                        f'SAFETY PRIORITY: blocked /cmd_vel_raw override (vx={msg.linear.x:.2f}, wz={msg.angular.z:.2f})'
                    )
            return

        if rclpy.ok():
            try:
                self.cmd_pub.publish(msg)
            except Exception:
                pass

    def scan_callback(self, msg: LaserScan):
        if not msg.ranges or msg.angle_increment == 0.0:
            return

        min_front = None
        angle = float(msg.angle_min)
        inc = float(msg.angle_increment)
        r_min = msg.range_min if math.isfinite(msg.range_min) and msg.range_min > 0.0 else 0.01
        r_max = msg.range_max if math.isfinite(msg.range_max) and msg.range_max > r_min else 50.0

        for r in msg.ranges:
            norm_ang = math.atan2(math.sin(angle), math.cos(angle))
            if abs(norm_ang) <= self.front_half_rad:
                if math.isfinite(r) and r_min <= r <= r_max:
                    if min_front is None or r < min_front:
                        min_front = r
            angle += inc

        if min_front is not None and min_front < self.stop_distance:
            self.estop_active = True
            self.publish_stop()
            if not self.last_logged_estop:
                self.get_logger().warn(
                    f'OBSTACLE STOP: front min={min_front:.3f} m < {self.stop_distance:.2f} m'
                )
                self.last_logged_estop = True
        else:
            self.estop_active = False
            if self.last_logged_estop:
                dist_str = f'{min_front:.3f} m' if min_front is not None else 'clear'
                self.get_logger().info(f'Path clear ({dist_str} >= {self.stop_distance:.2f} m)')
                self.last_logged_estop = False


def main(args=None):
    rclpy.init(args=args)
    node = SafeStopNode()

    def _handle_signal(signum, frame):
        if rclpy.ok():
            try:
                rclpy.shutdown()
            except Exception:
                pass

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException, RCLError):
        pass
    finally:
        node.estop_active = False
        if getattr(node, "override_timer", None) is not None:
            try:
                node.override_timer.cancel()
            except Exception:
                pass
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
