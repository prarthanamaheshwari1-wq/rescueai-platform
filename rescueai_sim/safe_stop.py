import math
import signal
import time

import rclpy
from rclpy.clock import Clock, ClockType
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


class SafeStopNode(Node):
    """Last-resort safety gate: /cmd_vel_raw -> /cmd_vel.

    - Scan stale/invalid        -> publish zero
    - Obstacle in front zone    -> block forward motion (reverse / rotate in place allowed)
    - Raw command timed out     -> publish zero
    Output is published at a fixed rate, so the rover never keeps an old command.
    """

    def __init__(self):
        super().__init__('safe_stop')
        # Higher than auto_patrol's emergency_stop_distance (0.55) for earlier obstacle stopping.
        self.declare_parameter('stop_distance', 0.85)
        self.declare_parameter('front_half_angle_deg', 30.0)
        self.declare_parameter('override_rate_hz', 50.0)
        self.declare_parameter('scan_timeout_sec', 3.0)
        self.declare_parameter('cmd_timeout_sec', 0.5)
        self.declare_parameter('allow_rotate_in_place', True)

        self.stop_distance = float(self.get_parameter('stop_distance').value)
        self.recovery_distance = max(self.stop_distance + 0.15, 1.0)
        self.front_half_rad = math.radians(float(self.get_parameter('front_half_angle_deg').value))
        override_rate_hz = max(10.0, float(self.get_parameter('override_rate_hz').value))
        self.scan_timeout_sec = max(0.1, float(self.get_parameter('scan_timeout_sec').value))
        self.cmd_timeout_sec = max(0.1, float(self.get_parameter('cmd_timeout_sec').value))
        self.allow_rotate = bool(self.get_parameter('allow_rotate_in_place').value)

        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.scan_sub = self.create_subscription(
            LaserScan, '/scan', self.scan_callback, qos_profile_sensor_data)
        self.cmd_sub = self.create_subscription(
            Twist, '/cmd_vel_raw', self.cmd_callback, 10)

        self.front_obstacle = False
        self.front_scan_valid = False
        self.last_scan_time = None      # time.monotonic()
        self.latest_cmd = Twist()
        self.last_cmd_time = None       # time.monotonic()
        self.last_state = None

        self.override_timer = self.create_timer(
            1.0 / override_rate_hz,
            self.override_loop,
            clock=Clock(clock_type=ClockType.STEADY_TIME),
        )
        self.get_logger().info(
            f'safe_stop started (threshold < {self.stop_distance:.2f} m, '
            f'output @ {override_rate_hz:.0f} Hz)'
        )

    # ------------------------------------------------------------------ utils
    def publish_stop(self):
        if not rclpy.ok():
            return
        try:
            self.cmd_pub.publish(Twist())
        except Exception:
            pass

    def _log_state(self, key, message, level='info'):
        if key == self.last_state:
            return
        self.last_state = key

        if level == 'error':
            self.get_logger().error(message)
        elif level == 'warn':
            self.get_logger().warn(message)
        else:
            self.get_logger().info(message)

    def _scan_stale(self):
        return (self.last_scan_time is None
                or time.monotonic() - self.last_scan_time > self.scan_timeout_sec)

    def _cmd_stale(self):
        return (self.last_cmd_time is None
                or time.monotonic() - self.last_cmd_time > self.cmd_timeout_sec)

    # -------------------------------------------------------------- callbacks
    def cmd_callback(self, msg: Twist):
        # Only store; the fixed-rate loop does the gating and publishing.
        self.latest_cmd = msg
        self.last_cmd_time = time.monotonic()

    def override_loop(self):
        if self._scan_stale() or not self.front_scan_valid:
            self.publish_stop()
            self._log_state('lidar_bad', 'LIDAR stale or invalid; stopping rover', 'error')
            return

        if self._cmd_stale():
            self.publish_stop()
            return

        cmd = self.latest_cmd

        if self.front_obstacle:
            moving_forward = cmd.linear.x > 1e-4 or abs(cmd.linear.y) > 1e-4
            rotating_only = (not moving_forward) and abs(cmd.angular.z) > 1e-4
            reversing = cmd.linear.x < -1e-4 and abs(cmd.linear.y) <= 1e-4

            allowed = (not moving_forward) and (reversing or (self.allow_rotate and rotating_only))
            if not allowed:
                self.publish_stop()
                return

        if rclpy.ok():
            self.cmd_pub.publish(cmd)

    def scan_callback(self, msg: LaserScan):
        if (not msg.ranges
                or not math.isfinite(msg.angle_increment)
                or msg.angle_increment == 0.0):
            return

        self.last_scan_time = time.monotonic()
        min_front = None
        angle = float(msg.angle_min)
        inc = float(msg.angle_increment)
        r_min = msg.range_min if math.isfinite(msg.range_min) and msg.range_min > 0.0 else 0.01
        r_max = msg.range_max if math.isfinite(msg.range_max) and msg.range_max > r_min else 50.0

        for r in msg.ranges:
            norm_ang = math.atan2(math.sin(angle), math.cos(angle))
            if abs(norm_ang) <= self.front_half_rad:
                if math.isinf(r) and r > 0.0:
                    reading = r_max              # nothing detected -> clear
                elif math.isfinite(r) and r_min <= r <= r_max:
                    reading = r
                else:
                    reading = None               # NaN / -inf / out of range
                if reading is not None and (min_front is None or reading < min_front):
                    min_front = reading
            angle += inc

        if min_front is None:
            self.front_scan_valid = False
            self.front_obstacle = False
            self.publish_stop()
            self._log_state('no_front', 'NO VALID FRONT LIDAR READINGS: stopping rover', 'error')

        elif min_front < self.stop_distance:
            self.front_scan_valid = True
            self.front_obstacle = True
            self._log_state(
                'obstacle',
                f'OBSTACLE STOP: front min={min_front:.3f} m; '
                'forward blocked, reverse/rotate allowed',
                'warn',
            )

        elif min_front >= self.recovery_distance:
            self.front_scan_valid = True
            self.front_obstacle = False
            self._log_state(
                'clear',
                f'Path recovered ({min_front:.3f} m >= '
                f'{self.recovery_distance:.2f} m)',
                'info',
            )

        else:
            self.front_scan_valid = True
            self._log_state(
                'recovery_wait',
                f'Waiting for recovery clearance: {min_front:.3f} m '
                f'(need {self.recovery_distance:.2f} m)',
                'warn',
            )

def _raise_keyboard_interrupt(signum, frame):
    raise KeyboardInterrupt


def main(args=None):
    # Handle Ctrl-C / SIGTERM ourselves so the final stop can still be published.
    if SignalHandlerOptions is not None:
        rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    else:
        rclpy.init(args=args)
    signal.signal(signal.SIGINT, _raise_keyboard_interrupt)
    signal.signal(signal.SIGTERM, _raise_keyboard_interrupt)

    node = SafeStopNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException, RCLError):
        pass
    finally:
        try:
            node.override_timer.cancel()
        except Exception:
            pass
        node.publish_stop()      # context is still valid here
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
