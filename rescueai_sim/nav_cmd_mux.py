#!/usr/bin/env python3
"""Control multiplexer for Nav2 (/cmd_vel_nav -> /cmd_vel_raw) with manual override support."""

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Twist
from std_msgs.msg import Int32


MANUAL_OVERRIDE_KEYS = {73, 105, 44, 74, 106, 76, 108, 75, 107}  # I/i, ',', J/j, L/l, K/k
RESUME_NAV_KEYS = {80, 112}  # P/p


class NavCmdMux(Node):
    """Forwards Nav2 velocity commands to /cmd_vel_raw unless paused by manual keys."""

    def __init__(self):
        super().__init__('nav_cmd_mux')
        self.declare_parameter('nav2_active', True)
        self.declare_parameter('cmd_timeout_sec', 0.5)

        self.nav2_active = bool(self.get_parameter('nav2_active').value)
        self.cmd_timeout_sec = float(self.get_parameter('cmd_timeout_sec').value)

        self.last_nav_cmd = Twist()
        self.last_nav_time = None
        self.paused_for_manual = False

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel_raw', 10)
        self.nav_sub = self.create_subscription(Twist, '/cmd_vel_nav', self._nav_cmd_cb, 10)
        self.key_sub = self.create_subscription(Int32, '/keyboard/keypress', self._key_cb, 10)
        self.timer = self.create_timer(0.05, self._tick)

        self.get_logger().info(
            f'nav_cmd_mux started (nav2_active={self.nav2_active}): /cmd_vel_nav -> /cmd_vel_raw'
        )

    def _nav_cmd_cb(self, msg: Twist):
        self.last_nav_cmd = msg
        self.last_nav_time = self.get_clock().now()

    def _key_cb(self, msg: Int32):
        code = int(msg.data)
        if code in MANUAL_OVERRIDE_KEYS:
            if not self.paused_for_manual:
                self.paused_for_manual = True
                self.cmd_pub.publish(Twist())
                self.get_logger().info('Manual key detected -> Nav2 mux paused (press P to resume)')
        elif code in RESUME_NAV_KEYS:
            if self.paused_for_manual:
                self.paused_for_manual = False
                self.get_logger().info('P pressed -> Nav2 mux resumed')

    def _tick(self):
        if not self.nav2_active or self.paused_for_manual:
            return
        if self.last_nav_time is None:
            return
        age = (self.get_clock().now() - self.last_nav_time).nanoseconds / 1e9
        if age <= self.cmd_timeout_sec:
            self.cmd_pub.publish(self.last_nav_cmd)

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
