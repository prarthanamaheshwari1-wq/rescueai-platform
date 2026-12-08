#!/usr/bin/env python3
"""Select manual or Nav2 commands before forwarding to SafeStop."""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import Int32


MANUAL_OVERRIDE_KEYS = {73, 105, 44, 74, 106, 76, 108, 75, 107}
RESUME_NAV_KEYS = {80, 112}


class NavCmdMux(Node):
    """The sole publisher of /cmd_vel_raw during normal mission operation."""

    def __init__(self):
        super().__init__('nav_cmd_mux')

        self.declare_parameter('nav2_active', True)
        self.declare_parameter('cmd_timeout_sec', 0.5)

        self.nav2_active = bool(self.get_parameter('nav2_active').value)
        self.cmd_timeout_sec = float(
            self.get_parameter('cmd_timeout_sec').value
        )

        self.last_nav_cmd = Twist()
        self.last_nav_time = None
        self.last_manual_cmd = Twist()
        self.last_manual_time = None
        self.paused_for_manual = False

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel_raw', 10)

        self.nav_sub = self.create_subscription(
            Twist, '/cmd_vel_nav', self._nav_cmd_cb, 10
        )
        self.manual_sub = self.create_subscription(
            Twist, '/cmd_vel_manual', self._manual_cmd_cb, 10
        )
        self.key_sub = self.create_subscription(
            Int32, '/keyboard/keypress', self._key_cb, 10
        )

        self.timer = self.create_timer(0.05, self._tick)

        self.get_logger().info(
            'nav_cmd_mux started: Nav2 /cmd_vel_nav and manual '
            '/cmd_vel_manual -> /cmd_vel_raw'
        )

    def _nav_cmd_cb(self, msg: Twist):
        self.last_nav_cmd = msg
        self.last_nav_time = self.get_clock().now()

    def _manual_cmd_cb(self, msg: Twist):
        self.last_manual_cmd = msg
        self.last_manual_time = self.get_clock().now()

    def _key_cb(self, msg: Int32):
        code = int(msg.data)

        if code in MANUAL_OVERRIDE_KEYS:
            if not self.paused_for_manual:
                self.paused_for_manual = True
                self.last_manual_cmd = Twist()
                self.last_manual_time = None
                self.cmd_pub.publish(Twist())
                self.get_logger().info(
                    'Manual key detected -> Nav2 paused; manual control selected'
                )

        elif code in RESUME_NAV_KEYS:
            if self.paused_for_manual:
                self.paused_for_manual = False

                # Require a NEW Nav2 command after resuming.
                self.last_nav_cmd = Twist()
                self.last_nav_time = None

                # Never forward a previously latched manual command after P.
                self.last_manual_cmd = Twist()
                self.last_manual_time = None

                self.cmd_pub.publish(Twist())
                self.get_logger().info(
                    'P pressed -> Nav2 selected; waiting for a fresh Nav2 command'
                )

    def _tick(self):
        now = self.get_clock().now()

        if not self.nav2_active:
            self.cmd_pub.publish(Twist())
            return

        if self.paused_for_manual:
            if self.last_manual_time is None:
                self.cmd_pub.publish(Twist())
                return

            age = (now - self.last_manual_time).nanoseconds / 1e9
            if age <= self.cmd_timeout_sec:
                self.cmd_pub.publish(self.last_manual_cmd)
            else:
                self.cmd_pub.publish(Twist())
            return

        if self.last_nav_time is None:
            self.cmd_pub.publish(Twist())
            return

        age = (now - self.last_nav_time).nanoseconds / 1e9
        if age <= self.cmd_timeout_sec:
            self.cmd_pub.publish(self.last_nav_cmd)
        else:
            self.cmd_pub.publish(Twist())

    def publish_stop(self):
        try:
            if rclpy.ok():
                self.cmd_pub.publish(Twist())
        except Exception:
            pass


def main(args=None):
    rclpy.init(args=args)
    node = NavCmdMux()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.publish_stop()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
