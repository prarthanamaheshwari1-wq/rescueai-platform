import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32
from geometry_msgs.msg import Twist


class KeyboardControl(Node):
    def __init__(self):
        super().__init__('keyboard_control')

        self.declare_parameter('linear_speed', 0.12)
        self.declare_parameter('angular_speed', 0.35)

        self.linear_speed = float(
            self.get_parameter('linear_speed').value
        )
        self.angular_speed = float(
            self.get_parameter('angular_speed').value
        )

        self.cmd_pub = self.create_publisher(
            Twist, '/cmd_vel_raw', 10
        )

        self.key_sub = self.create_subscription(
            Int32,
            '/keyboard/keypress',
            self.key_callback,
            10
        )

        self.current_cmd = Twist()

        self.timer = self.create_timer(
            0.05, self.publish_command
        )

        self.get_logger().info(
            'Continuous keyboard control ready: '
            'i=forward, comma=backward, '
            'j=left, l=right, k=stop'
        )

    def key_callback(self, msg):
        key = msg.data
        cmd = Twist()

        if key == 73:          # i - forward
            cmd.linear.x = self.linear_speed
        elif key == 44:        # comma - backward
            cmd.linear.x = -self.linear_speed
        elif key == 74:        # j - left
            cmd.angular.z = self.angular_speed
        elif key == 76:        # l - right
            cmd.angular.z = -self.angular_speed
        elif key == 75:        # k - stop
            self.current_cmd = Twist()
            return
        else:
            return

        self.current_cmd = cmd

    def publish_command(self):
        self.cmd_pub.publish(self.current_cmd)


def main(args=None):
    rclpy.init(args=args)
    node = KeyboardControl()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.cmd_pub.publish(Twist())
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
