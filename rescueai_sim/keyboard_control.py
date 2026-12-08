import time

import rclpy
from rclpy.node import Node
from std_msgs.msg import Int32
from geometry_msgs.msg import Twist


class KeyboardControl(Node):
    FORWARD_KEYS = {73, 105}    # 'I', 'i'
    BACKWARD_KEYS = {44}        # ','
    LEFT_KEYS = {74, 106}       # 'J', 'j'
    RIGHT_KEYS = {76, 108}      # 'L', 'l'
    STOP_KEYS = {75, 107}       # 'K', 'k'

    def __init__(self):
        super().__init__('keyboard_control')

        self.declare_parameter('linear_speed', 0.16)
        self.declare_parameter('angular_speed', 0.45)
        self.declare_parameter('command_timeout_sec', 0.0)  # 0.0 = latch mode (no timeout); 0.5 = hold-to-move

        self.linear_speed = float(self.get_parameter('linear_speed').value)
        self.angular_speed = float(self.get_parameter('angular_speed').value)
        self.command_timeout_sec = float(
            self.get_parameter('command_timeout_sec').value
        )

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel_raw', 10)
        self.key_sub = self.create_subscription(
            Int32,
            '/keyboard/keypress',
            self.key_callback,
            10,
        )

        self.current_cmd = Twist()
        self.last_action = 'STOP'
        self.last_command_time = None

        self.timer = self.create_timer(0.05, self.publish_command)

        self.get_logger().info(
            'Continuous keyboard control ready on /keyboard/keypress -> /cmd_vel_raw: '
            'I/i=forward, ,=backward, J/j=left, L/l=right, K/k=stop'
        )

    def key_callback(self, msg: Int32):
        key = int(msg.data)
        cmd = Twist()

        if key in self.FORWARD_KEYS:
            cmd.linear.x = self.linear_speed
            action = f'FORWARD (linear.x={cmd.linear.x:.2f})'
        elif key in self.BACKWARD_KEYS:
            cmd.linear.x = -self.linear_speed
            action = f'BACKWARD (linear.x={cmd.linear.x:.2f})'
        elif key in self.LEFT_KEYS:
            cmd.angular.z = self.angular_speed
            action = f'LEFT (angular.z={cmd.angular.z:.2f})'
        elif key in self.RIGHT_KEYS:
            cmd.angular.z = -self.angular_speed
            action = f'RIGHT (angular.z={cmd.angular.z:.2f})'
        elif key in self.STOP_KEYS:
            self.current_cmd = Twist()
            self.last_command_time = None
            if self.last_action != 'STOP':
                self.last_action = 'STOP'
                self.get_logger().info(f'Key {key} -> STOP')
            return
        else:
            return

        self.current_cmd = cmd
        self.last_command_time = time.monotonic()
        if action != self.last_action:
            self.last_action = action
            self.get_logger().info(f'Key {key} -> {action}')

    def publish_command(self):
        if (
            self.command_timeout_sec > 0.0
            and self.last_command_time is not None
            and time.monotonic() - self.last_command_time > self.command_timeout_sec
        ):
            self.current_cmd = Twist()
            self.last_command_time = None
            self.last_action = 'STOP'
            self.get_logger().warn('Command timeout -> automatic STOP')

        self.cmd_pub.publish(self.current_cmd)


def main(args=None):
    rclpy.init(args=args)
    node = KeyboardControl()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            node.cmd_pub.publish(Twist())
        except Exception:
            pass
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
