#!/usr/bin/env python3
"""Multi-waypoint rescue/inspection mission runner using Nav2 NavigateToPose."""

import json
import math
import signal
import time

import rclpy
from rclpy.action import ActionClient
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from nav2_msgs.action import NavigateToPose
from std_msgs.msg import Int32, String

try:
    from rclpy._rclpy_pybind11 import RCLError
except ImportError:  # pragma: no cover
    RCLError = RuntimeError

try:
    from rclpy.signals import SignalHandlerOptions
except ImportError:  # older ROS 2 distros
    SignalHandlerOptions = None


DEFAULT_WAYPOINTS_JSON = json.dumps([
    {"name": "WP1_Staging", "x": 1.2, "y": 0.0, "yaw_deg": 0.0},
    {"name": "WP2_Sector_North", "x": 0.0, "y": 2.0, "yaw_deg": 90.0},
    {"name": "WP3_Return_Base", "x": 0.0, "y": 0.0, "yaw_deg": 0.0},
])


class RescueMissionRunner(Node):
    """Executes a sequence of warehouse waypoints via /navigate_to_pose and reports status."""

    MANUAL_OVERRIDE_KEYS = {73, 105, 44, 74, 106, 76, 108, 75, 107}  # I/i, ',', J/j, L/l, K/k
    RESUME_MISSION_KEYS = {80, 112}  # P/p

    def __init__(self):
        super().__init__('rescue_mission_runner')

        self.declare_parameter('waypoints_json', DEFAULT_WAYPOINTS_JSON)
        self.declare_parameter('frame_id', 'map')
        self.declare_parameter('max_retries_per_waypoint', 1)
        self.declare_parameter('waypoint_dwell_sec', 1.0)
        self.declare_parameter('auto_start', True)

        self.frame_id = str(self.get_parameter('frame_id').value)
        self.max_retries = max(0, int(self.get_parameter('max_retries_per_waypoint').value))
        self.dwell_sec = max(0.0, float(self.get_parameter('waypoint_dwell_sec').value))
        self.auto_start = bool(self.get_parameter('auto_start').value)

        raw_json = str(self.get_parameter('waypoints_json').value)
        self.waypoints = self._parse_waypoints(raw_json)

        self.status_pub = self.create_publisher(String, '/rescue_mission/status', 10)
        self.key_sub = self.create_subscription(
            Int32, '/keyboard/keypress', self._key_cb, 10
        )
        self.nav_client = ActionClient(self, NavigateToPose, '/navigate_to_pose')

        self.current_idx = 0
        self.retries_used = 0
        self.paused = False
        self.completed = False
        self.aborted = False
        self.goal_in_flight = False
        self.active_goal_handle = None
        self.dwell_until_mono = 0.0
        self.server_ready_logged = False
        self.last_status_summary = None

        self.timer = self.create_timer(0.25, self._tick)
        self._publish_status(
            'IDLE',
            f'Loaded {len(self.waypoints)} waypoints (auto_start={self.auto_start})'
        )

    @staticmethod
    def _parse_waypoints(raw_json: str):
        try:
            parsed = json.loads(raw_json)
            if not isinstance(parsed, list) or not parsed:
                raise ValueError('waypoints_json must be a non-empty list')
            clean = []
            for idx, item in enumerate(parsed):
                clean.append({
                    'name': str(item.get('name', f'WP{idx + 1}')),
                    'x': float(item['x']),
                    'y': float(item['y']),
                    'yaw_deg': float(item.get('yaw_deg', 0.0)),
                })
            return clean
        except Exception as exc:
            raise ValueError(f'Invalid waypoints_json parameter: {exc}') from exc

    @staticmethod
    def _yaw_to_quat(yaw_deg: float):
        yaw = math.radians(yaw_deg)
        half = 0.5 * yaw
        return 0.0, 0.0, math.sin(half), math.cos(half)

    def _publish_status(self, state: str, detail: str):
        wp = self.waypoints[self.current_idx] if self.current_idx < len(self.waypoints) else None
        payload = {
            'state': state,
            'waypoint_index': self.current_idx,
            'total_waypoints': len(self.waypoints),
            'waypoint_name': wp['name'] if wp else 'NONE',
            'paused': self.paused,
            'detail': detail,
        }
        msg = String()
        msg.data = json.dumps(payload)
        self.status_pub.publish(msg)

        summary = f'[{state}] {payload["waypoint_name"]} ({self.current_idx + 1}/{len(self.waypoints)}): {detail}'
        if summary != self.last_status_summary:
            self.last_status_summary = summary
            self.get_logger().info(summary)

    def _key_cb(self, msg: Int32):
        code = int(msg.data)
        if code in self.MANUAL_OVERRIDE_KEYS and not self.paused and not self.completed:
            self.paused = True
            self._publish_status('PAUSED', 'Manual override key received; press P to resume mission')
        elif code in self.RESUME_MISSION_KEYS and self.paused:
            self.paused = False
            self._publish_status('RESUMED', 'Resuming mission waypoint sequence')

    def _build_goal(self, wp: dict) -> NavigateToPose.Goal:
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = self.frame_id
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = wp['x']
        goal.pose.pose.position.y = wp['y']
        goal.pose.pose.position.z = 0.0

        qx, qy, qz, qw = self._yaw_to_quat(wp['yaw_deg'])
        goal.pose.pose.orientation.x = qx
        goal.pose.pose.orientation.y = qy
        goal.pose.pose.orientation.z = qz
        goal.pose.pose.orientation.w = qw
        return goal

    def _send_current_waypoint(self):
        if self.goal_in_flight or self.current_idx >= len(self.waypoints):
            return
        wp = self.waypoints[self.current_idx]
        self.goal_in_flight = True
        goal_msg = self._build_goal(wp)
        self._publish_status(
            'NAVIGATING',
            f'Sending goal ({wp["x"]:.2f}, {wp["y"]:.2f}, yaw={wp["yaw_deg"]:.1f} deg)'
        )
        send_future = self.nav_client.send_goal_async(goal_msg, feedback_callback=self._feedback_cb)
        send_future.add_done_callback(self._goal_response_cb)

    def _feedback_cb(self, feedback_msg):
        dist = float(feedback_msg.feedback.distance_remaining)
        wp = self.waypoints[self.current_idx] if self.current_idx < len(self.waypoints) else {'name': 'UNKNOWN'}
        self.get_logger().debug(f'{wp["name"]} distance_remaining={dist:.2f} m')

    def _goal_response_cb(self, future):
        try:
            goal_handle = future.result()
        except Exception as exc:
            self.goal_in_flight = False
            self._handle_goal_failure(f'Goal send exception: {exc}')
            return

        if not goal_handle or not goal_handle.accepted:
            self.goal_in_flight = False
            self._handle_goal_failure('NavigateToPose goal rejected by server')
            return

        self.active_goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._goal_result_cb)

    def _goal_result_cb(self, future):
        self.goal_in_flight = False
        self.active_goal_handle = None

        try:
            wrapped = future.result()
            status = wrapped.status
            error_code = int(wrapped.result.error_code)
        except Exception as exc:
            self._handle_goal_failure(f'Result exception: {exc}')
            return

        wp = self.waypoints[self.current_idx]
        if status == GoalStatus.STATUS_SUCCEEDED and error_code == 0:
            self.retries_used = 0
            self.dwell_until_mono = time.monotonic() + self.dwell_sec
            self._publish_status(
                'WAYPOINT_REACHED',
                f'Reached {wp["name"]} ({wp["x"]:.2f}, {wp["y"]:.2f}); dwelling {self.dwell_sec:.1f}s'
            )
            self.current_idx += 1
        elif status == GoalStatus.STATUS_CANCELED:
            self._publish_status('CANCELED', f'Goal canceled at {wp["name"]}')
        else:
            self._handle_goal_failure(f'Goal ended with status={status}, error_code={error_code}')

    def _handle_goal_failure(self, reason: str):
        wp = self.waypoints[self.current_idx]
        if self.retries_used < self.max_retries:
            self.retries_used += 1
            self._publish_status(
                'RETRYING',
                f'{reason} — retry {self.retries_used}/{self.max_retries} for {wp["name"]}'
            )
        else:
            self.aborted = True
            self._publish_status(
                'FAILED',
                f'{reason} — exhausted retries for {wp["name"]}; mission halted'
            )

    def _tick(self):
        if self.completed or self.aborted or not self.auto_start:
            return
        if self.paused:
            return
        if time.monotonic() < self.dwell_until_mono:
            return
        if self.goal_in_flight:
            return

        if self.current_idx >= len(self.waypoints):
            self.completed = True
            self._publish_status('MISSION_COMPLETE', f'All {len(self.waypoints)} waypoints completed')
            return

        if not self.nav_client.server_is_ready():
            if not self.server_ready_logged:
                self.server_ready_logged = True
                self._publish_status('WAITING_NAV2', 'Waiting for /navigate_to_pose action server...')
            return

        self._send_current_waypoint()

    def cancel_active_goal(self):
        if self.active_goal_handle is not None:
            try:
                self.active_goal_handle.cancel_goal_async()
            except Exception:
                pass


def _raise_keyboard_interrupt(signum, frame):
    raise KeyboardInterrupt


def main(args=None):
    if SignalHandlerOptions is not None:
        rclpy.init(args=args, signal_handler_options=SignalHandlerOptions.NO)
    else:
        rclpy.init(args=args)
    signal.signal(signal.SIGINT, _raise_keyboard_interrupt)
    signal.signal(signal.SIGTERM, _raise_keyboard_interrupt)

    node = RescueMissionRunner()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException, RCLError):
        pass
    finally:
        node.cancel_active_goal()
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
