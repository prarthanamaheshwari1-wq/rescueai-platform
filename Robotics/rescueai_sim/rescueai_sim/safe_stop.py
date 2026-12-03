import math
import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan


class SafeStopNode(Node):
    def __init__(self):
        super().__init__('safe_stop')
        self.declare_parameter('stop_distance', 0.60)
        self.declare_parameter('front_half_angle_deg', 30.0)
        self.stop_distance = float(self.get_parameter('stop_distance').value)
        self.front_half_rad = math.radians(float(self.get_parameter('front_half_angle_deg').value))

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.scan_sub = self.create_subscription(LaserScan, '/scan', self.scan_callback, 10)
        self.last_triggered = False
        self.get_logger().info(f'safe_stop started with safety threshold < {self.stop_distance:.2f} m')

    def publish_stop(self):
        stop_msg = Twist()
        self.cmd_pub.publish(stop_msg)

    def scan_callback(self, msg: LaserScan):
        min_front = None
        angle = msg.angle_min
        for r in msg.ranges:
            norm_ang = math.atan2(math.sin(angle), math.cos(angle))
            if abs(norm_ang) <= self.front_half_rad:
                if math.isfinite(r) and msg.range_min <= r <= msg.range_max:
                    if min_front is None or r < min_front:
                        min_front = r
            angle += msg.angle_increment

        if min_front is not None and min_front < self.stop_distance:
            self.publish_stop()
            if not self.last_triggered:
                self.get_logger().warn(f'OBSTACLE STOP: front min={min_front:.3f} m < {self.stop_distance:.2f} m')
                self.last_triggered = True
        else:
            if self.last_triggered:
                dist_str = f'{min_front:.3f} m' if min_front is not None else 'clear'
                self.get_logger().info(f'Path clear ({dist_str} >= {self.stop_distance:.2f} m)')
                self.last_triggered = False


def main(args=None):
    rclpy.init(args=args)
    node = SafeStopNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.publish_stop()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
