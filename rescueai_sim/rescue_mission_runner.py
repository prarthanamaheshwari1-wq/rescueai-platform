#!/usr/bin/env python3
import json
import math
import signal
import time

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from lifecycle_msgs.srv import GetState
from nav2_msgs.action import NavigateToPose
import rclpy
from rclpy.action import ActionClient
from rclpy.clock import Clock, ClockType
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from std_msgs.msg import Int32, String

try:
    from rclpy._rclpy_pybind11 import RCLError
except ImportError:  # pragma: no cover
    RCLError = RuntimeError

try:
    from rclpy.signals import SignalHandlerOptions
except ImportError:  # older ROS 2 distros
    SignalHandlerOptions = None


DEFAULT_WAYPOINTS_JSON = json.dumps(
    [
        {'name': 'WP1_Staging', 'x': 1.2, 'y': 0.0, 'yaw_deg': 0.0},
        {'name': 'WP2_Sector_North', 'x': -0.38, 'y': 2.20, 'yaw_deg': 90.0},
        {'name': 'WP3_Return_Base', 'x': 0.0, 'y': 0.0, 'yaw_deg': 0.0},
    ]
)

ALLOWED_SURVIVOR_IDS = {'survivor_1', 'survivor_2', 'survivor_3'}
CANCEL_RESEND_SEC = 1.0  # resend a cancel if the goal is still active
STATE_REQUEST_TIMEOUT = 3.0  # abandon a lost lifecycle query
REPORT_PERIOD_SEC = 5.0  # how often to explain why nothing is happening
STALL_SEC = 10.0  # warn if the pose does not change for this long


class RescueMissionRunner(Node):
    """Executes warehouse waypoints via /navigate_to_pose and handles AI decisions."""

    MANUAL_OVERRIDE_KEYS = {73, 105, 44, 74, 106, 76, 108, 75, 107}  # I/i, ',', J/j, L/l, K/k
    RESUME_MISSION_KEYS = {80, 112}  # P/p

    def __init__(self):
        super().__init__('rescue_mission_runner')

        self.declare_parameter('waypoints_json', DEFAULT_WAYPOINTS_JSON)
        self.declare_parameter('frame_id', 'map')
        self.declare_parameter('max_retries_per_waypoint', 1)
        self.declare_parameter('retry_delay_sec', 3.0)
        self.declare_parameter('waypoint_dwell_sec', 1.0)
        self.declare_parameter('auto_start', True)
        self.declare_parameter('survivor_confidence_threshold', 0.65)
        self.declare_parameter('survivor_max_age_sec', 10.0)

        self.frame_id = str(self.get_parameter('frame_id').value)
        self.max_retries = max(0, int(self.get_parameter('max_retries_per_waypoint').value))
        self.retry_delay = max(0.0, float(self.get_parameter('retry_delay_sec').value))
        self.dwell_sec = max(0.0, float(self.get_parameter('waypoint_dwell_sec').value))
        self.auto_start = bool(self.get_parameter('auto_start').value)
        self.survivor_confidence_threshold = float(
            self.get_parameter('survivor_confidence_threshold').value
        )
        self.survivor_max_age_sec = max(
            0.1, float(self.get_parameter('survivor_max_age_sec').value)
        )

        raw_json = str(self.get_parameter('waypoints_json').value)
        self.waypoints = self._parse_waypoints(raw_json)

        self.status_pub = self.create_publisher(String, '/rescue_mission/status', 10)
        self.key_sub = self.create_subscription(Int32, '/keyboard/keypress', self._key_cb, 10)
        self.ai_decision_sub = self.create_subscription(
            String, '/rescue_ai/decision', self._ai_decision_cb, 10
        )
        self.nav_client = ActionClient(self, NavigateToPose, '/navigate_to_pose')

        self.current_idx = 0
        self.retries_used = 0
        self.paused = False
        self.ai_hold_active = False
        self.pause_reason = ''
        self.cancel_requested = False
        self.cancel_sent_mono = 0.0
        self.completed = False
        self.aborted = False
        self.goal_in_flight = False
        self.active_goal_handle = None
        self.active_goal_kind = None
        self.dwell_until_mono = 0.0
        self.bt_navigator_active = False
        self.bt_state_future = None
        self.bt_state_sent_mono = 0.0
        self.bt_state_client = self.create_client(GetState, '/bt_navigator/get_state')
        self.last_status_summary = None
        self.last_report_mono = time.monotonic()
        self.last_pose = None
        self.last_motion_mono = time.monotonic()
        self.distance_remaining = None

        self.active_survivor_goal = None
        self.saved_waypoint_idx = None
        self.saved_completed = False
        self.returning_to_waypoint = False
        self.visited_survivor_ids = set()
        self.current_phase = 'IDLE'
        self.scan_sector_active = False

        self.timer = self.create_timer(
            0.25, self._tick, clock=Clock(clock_type=ClockType.STEADY_TIME)
        )
        self._publish_status(
            'IDLE',
            f'Loaded {len(self.waypoints)} waypoints (auto_start={self.auto_start})',
            phase='IDLE',
        )

    @staticmethod
    def _parse_waypoints(raw_json: str):
        try:
            parsed = json.loads(raw_json)
            if not isinstance(parsed, list) or not parsed:
                raise ValueError('waypoints_json must be a non-empty list')
            clean = []
            for idx, item in enumerate(parsed):
                clean.append(
                    {
                        'name': str(item.get('name', f'WP{idx + 1}')),
                        'x': float(item['x']),
                        'y': float(item['y']),
                        'yaw_deg': float(item.get('yaw_deg', 0.0)),
                    }
                )
            return clean
        except Exception as exc:
            raise ValueError(f'Invalid waypoints_json parameter: {exc}') from exc

    @staticmethod
    def _yaw_to_quat(yaw_deg: float):
        yaw = math.radians(yaw_deg)
        half = 0.5 * yaw
        return 0.0, 0.0, math.sin(half), math.cos(half)

    def _compute_phase(self, state: str) -> str:
        if state == 'FAILED' or self.aborted:
            return 'MISSION_ABORT'
        if state == 'MISSION_COMPLETE' or self.completed:
            return 'MISSION_COMPLETE'
        if self.ai_hold_active:
            return 'AI_SAFETY_HOLD'
        if self.paused and self.pause_reason == 'manual':
            return 'MANUAL_PAUSE'
        if self.paused:
            return 'WAITING_FOR_OPERATOR_RESUME'
        if self.active_survivor_goal is not None:
            if state == 'SURVIVOR_REACHED':
                return 'SURVIVOR_REACHED'
            if state == 'SURVIVOR_VALIDATION':
                return 'SURVIVOR_TARGET_VALIDATION'
            return 'SURVIVOR_NAVIGATION'
        if self.returning_to_waypoint:
            return 'RETURNING_TO_WAYPOINT'
        if state == 'WAITING_NAV2':
            return 'WAITING_NAV2'
        if self.goal_in_flight or state == 'NAVIGATING':
            return 'NORMAL_WAYPOINT_NAVIGATION'
        return 'IDLE'

    def _publish_status(self, state: str, detail: str, phase: str | None = None):
        total = len(self.waypoints)
        wp = self.waypoints[self.current_idx] if self.current_idx < total else None
        active_surv_id = self.active_survivor_goal['id'] if self.active_survivor_goal else None
        computed_phase = phase or self._compute_phase(state)
        self.current_phase = computed_phase

        payload = {
            'state': state,
            'phase': computed_phase,
            'waypoint_index': self.current_idx,
            'total_waypoints': total,
            'waypoint_name': wp['name'] if wp else 'NONE',
            'paused': self.paused,
            'ai_hold_active': self.ai_hold_active,
            'manual_paused': bool(self.paused and self.pause_reason == 'manual'),
            'awaiting_operator_resume': bool(self.paused and not self.ai_hold_active),
            'survivor_id': active_surv_id,
            'returning_to_waypoint': self.returning_to_waypoint,
            'detail': detail,
        }
        msg = String()
        msg.data = json.dumps(payload)
        self.status_pub.publish(msg)

        number = min(self.current_idx + 1, total)
        summary = f'[{state}] {payload["waypoint_name"]} ({number}/{total}): {detail}'
        if summary != self.last_status_summary:
            self.last_status_summary = summary
            self.get_logger().info(summary)

    def _request_cancel(self):
        self.cancel_requested = True
        if self.active_goal_handle is None:
            return
        self.cancel_sent_mono = time.monotonic()
        try:
            future = self.active_goal_handle.cancel_goal_async()
            future.add_done_callback(self._cancel_response_cb)
        except Exception as exc:
            self.get_logger().error(f'Goal cancellation request failed: {exc}')

    def _cancel_response_cb(self, future):
        try:
            if not future.result().goals_canceling:
                self.get_logger().warn('Nav2 did not accept the cancel request')
        except Exception as exc:
            self.get_logger().error(f'Cancel response error: {exc}')

    def _clear_temporary_survivor_on_hold(self):
        if self.active_survivor_goal is not None:
            self.active_survivor_goal = None
        if self.active_goal_kind == 'survivor':
            self.active_goal_kind = None
            if self.goal_in_flight:
                self._request_cancel()

    def _pause_mission(self, reason: str, source: str):
        if self.completed or self.aborted:
            return

        if source == 'ai':
            self.ai_hold_active = True
            self._clear_temporary_survivor_on_hold()

        self.paused = True
        self.pause_reason = source
        self._publish_status('PAUSED', reason)

        if not self.cancel_requested and self.goal_in_flight:
            self._request_cancel()

    def _key_cb(self, msg: Int32):
        code = int(msg.data)

        if code in self.MANUAL_OVERRIDE_KEYS and not self.paused and not self.completed:
            self._pause_mission(
                'Manual override received; active Nav2 goal cancellation requested',
                'manual',
            )

        elif code in self.RESUME_MISSION_KEYS and (self.paused or self.aborted):
            if self.ai_hold_active:
                self._publish_status(
                    'PAUSED',
                    'AI safety hold is still active; wait for it to clear, then press P',
                    phase='AI_SAFETY_HOLD',
                )
                return

            self.paused = False
            self.pause_reason = ''
            self.aborted = False
            self.cancel_requested = False
            self.retries_used = 0
            self.dwell_until_mono = 0.0
            if self.saved_waypoint_idx is not None and self.active_survivor_goal is None:
                self.current_idx = self.saved_waypoint_idx
                self.completed = self.saved_completed
                self.saved_waypoint_idx = None
                self.saved_completed = False
                self.returning_to_waypoint = True
            self._publish_status(
                'RESUMED',
                'Operator resumed mission; current waypoint will be preserved',
                phase='RETURNING_TO_WAYPOINT' if self.returning_to_waypoint else 'IDLE',
            )

    def _validate_survivor_target(self, payload: dict) -> tuple[bool, dict | None, str]:
        target_id = payload.get('target_survivor_id')
        det = payload.get('target_survivor')

        if not isinstance(det, dict):
            survivors = payload.get('survivors')
            if isinstance(survivors, list):
                for item in survivors:
                    if (
                        isinstance(item, dict)
                        and item.get('id') == target_id
                        and item.get('identified') is True
                    ):
                        det = item
                        break

        if not isinstance(det, dict):
            return False, None, 'missing validated target_survivor object'

        sid = det.get('id') or target_id
        if not isinstance(sid, str) or sid not in ALLOWED_SURVIVOR_IDS:
            return False, None, f'invalid survivor id {sid!r}'

        if det.get('identified') is not True:
            return False, None, f'survivor {sid} is not identified'

        try:
            conf = float(det.get('confidence', math.nan))
        except (TypeError, ValueError):
            return False, None, f'invalid confidence for {sid}'
        if not math.isfinite(conf) or conf < self.survivor_confidence_threshold:
            return (
                False,
                None,
                f'confidence {conf} below threshold {self.survivor_confidence_threshold}',
            )

        if 'x' not in det or 'y' not in det or det['x'] is None or det['y'] is None:
            return False, None, f'missing coordinates for {sid}'
        try:
            x_val = float(det['x'])
            y_val = float(det['y'])
        except (TypeError, ValueError):
            return False, None, f'non-numeric coordinates for {sid}'
        if not (math.isfinite(x_val) and math.isfinite(y_val)):
            return False, None, f'non-finite coordinates for {sid}'

        frame_id = det.get('frame_id')
        if not isinstance(frame_id, str) or frame_id != self.frame_id:
            return False, None, f'unsupported frame_id {frame_id!r} (expected {self.frame_id!r})'

        if 'age_sec' in det and det['age_sec'] is not None:
            try:
                age_sec = float(det['age_sec'])
            except (TypeError, ValueError):
                return False, None, f'invalid age_sec for {sid}'
            if not math.isfinite(age_sec) or age_sec < 0.0 or age_sec > self.survivor_max_age_sec:
                return False, None, f'stale detection for {sid} (age={age_sec})'

        yaw_deg = 0.0
        if 'yaw_deg' in det and det['yaw_deg'] is not None:
            try:
                parsed_yaw = float(det['yaw_deg'])
                if math.isfinite(parsed_yaw):
                    yaw_deg = parsed_yaw
            except (TypeError, ValueError):
                pass

        return (
            True,
            {
                'id': sid,
                'x': x_val,
                'y': y_val,
                'yaw_deg': yaw_deg,
                'frame_id': frame_id,
                'confidence': conf,
            },
            'valid',
        )

    def _handle_prioritize_survivor(self, payload: dict):
        self._publish_status(
            'SURVIVOR_VALIDATION',
            'Validating survivor prioritization target',
            phase='SURVIVOR_TARGET_VALIDATION',
        )

        if self.ai_hold_active or self.paused or self.aborted:
            self._publish_status(
                'PAUSED' if self.paused else 'FAILED',
                'Ignoring PRIORITIZE_SURVIVOR while safety hold, pause, or abort is active',
            )
            return

        valid, target, reason = self._validate_survivor_target(payload)
        if not valid or target is None:
            self.get_logger().warn(f'Rejected PRIORITIZE_SURVIVOR: {reason}')
            self._publish_status(
                'SURVIVOR_INVALID',
                f'Rejected survivor target: {reason}',
            )
            return

        sid = target['id']
        if self.active_survivor_goal is not None and self.active_survivor_goal['id'] == sid:
            return
        if sid in self.visited_survivor_ids:
            return

        if self.saved_waypoint_idx is None:
            self.saved_waypoint_idx = self.current_idx
            self.saved_completed = self.completed

        self.completed = False
        self.returning_to_waypoint = False
        self.scan_sector_active = False
        self.active_survivor_goal = target

        if self.goal_in_flight and self.active_goal_kind == 'waypoint':
            self._request_cancel()
            self._publish_status(
                'SURVIVOR_NAVIGATING',
                f'Preempting waypoint goal for {sid} at ({target["x"]:.2f}, {target["y"]:.2f})',
                phase='SURVIVOR_NAVIGATION',
            )
            return

        if not self.goal_in_flight:
            self._send_survivor_goal(target)

    def _ai_decision_cb(self, msg: String):
        try:
            payload = json.loads(msg.data)
            if not isinstance(payload, dict):
                return
        except (json.JSONDecodeError, TypeError):
            self.get_logger().warn('Ignoring malformed AI decision message')
            return

        decision = str(payload.get('decision', '')).strip().upper()
        rationale = str(payload.get('rationale', ''))

        if not decision:
            return

        if decision in {'HOLD_SENSOR', 'HOLD_HAZARD'}:
            self.ai_hold_active = True
            self._pause_mission(
                f'AI safety hold: {decision}. {rationale}',
                'ai',
            )
            return

        if self.ai_hold_active:
            self.ai_hold_active = False
            if self.paused:
                self._publish_status(
                    'PAUSED',
                    'AI hold cleared; operator must press P to resume',
                    phase='WAITING_FOR_OPERATOR_RESUME',
                )
            return

        if decision == 'PRIORITIZE_SURVIVOR':
            self._handle_prioritize_survivor(payload)
            return

        if decision == 'CONTINUE_MISSION':
            self.scan_sector_active = False
            if not self.paused and not self.aborted and not self.completed:
                if self.active_survivor_goal is None and not self.goal_in_flight:
                    self._publish_status(
                        'IDLE' if not self.returning_to_waypoint else 'RETURNING_TO_WAYPOINT',
                        rationale or 'Continuing normal mission',
                    )
            return

        if decision == 'SCAN_SECTOR':
            self.scan_sector_active = True
            if (
                not self.paused
                and not self.aborted
                and not self.completed
                and not self.goal_in_flight
                and self.active_survivor_goal is None
                and self.current_idx < len(self.waypoints)
            ):
                self._publish_status(
                    'SCANNING_SECTOR',
                    rationale or 'Scanning sector safely in place (no velocity override)',
                    phase='IDLE',
                )
            return

    def _build_goal_from_coords(self, x: float, y: float, yaw_deg: float) -> NavigateToPose.Goal:
        goal = NavigateToPose.Goal()
        goal.pose = PoseStamped()
        goal.pose.header.frame_id = self.frame_id
        goal.pose.pose.position.x = float(x)
        goal.pose.pose.position.y = float(y)
        goal.pose.pose.position.z = 0.0

        qx, qy, qz, qw = self._yaw_to_quat(float(yaw_deg))
        goal.pose.pose.orientation.x = qx
        goal.pose.pose.orientation.y = qy
        goal.pose.pose.orientation.z = qz
        goal.pose.pose.orientation.w = qw
        return goal

    def _build_goal(self, wp: dict) -> NavigateToPose.Goal:
        return self._build_goal_from_coords(wp['x'], wp['y'], wp['yaw_deg'])

    def _bt_navigator_state_cb(self, future):
        if future is not self.bt_state_future:
            return
        self.bt_state_future = None

        try:
            response = future.result()
        except Exception as exc:
            self.get_logger().warn(f'Could not read /bt_navigator lifecycle state: {exc}')
            return

        if int(response.current_state.id) == 3:
            self.bt_navigator_active = True
            self._publish_status(
                'NAV2_READY',
                '/bt_navigator is ACTIVE; mission can start',
            )

    def _check_bt_navigator(self):
        now = time.monotonic()
        if self.bt_state_future is not None:
            if now - self.bt_state_sent_mono < STATE_REQUEST_TIMEOUT:
                return
            self.bt_state_future = None
        if self.bt_state_client.service_is_ready():
            self.bt_state_sent_mono = now
            self.bt_state_future = self.bt_state_client.call_async(GetState.Request())
            self.bt_state_future.add_done_callback(self._bt_navigator_state_cb)

    def _send_survivor_goal(self, target: dict):
        if self.goal_in_flight or self.paused or self.ai_hold_active or self.aborted:
            return
        self.goal_in_flight = True
        self.active_goal_kind = 'survivor'
        self.cancel_requested = False
        self.last_pose = None
        self.distance_remaining = None
        self.last_motion_mono = time.monotonic()
        goal_msg = self._build_goal_from_coords(
            target['x'], target['y'], float(target.get('yaw_deg') or 0.0)
        )
        self._publish_status(
            'SURVIVOR_NAVIGATING',
            f'Navigating to {target["id"]} ({target["x"]:.2f}, {target["y"]:.2f})',
            phase='SURVIVOR_NAVIGATION',
        )
        send_future = self.nav_client.send_goal_async(
            goal_msg, feedback_callback=self._feedback_cb
        )
        send_future.add_done_callback(self._goal_response_cb)

    def _send_current_waypoint(self):
        if self.goal_in_flight or self.current_idx >= len(self.waypoints):
            return
        wp = self.waypoints[self.current_idx]
        self.goal_in_flight = True
        self.active_goal_kind = 'waypoint'
        self.cancel_requested = False
        self.last_pose = None
        self.distance_remaining = None
        self.last_motion_mono = time.monotonic()
        goal_msg = self._build_goal(wp)
        state_name = 'RETURNING_TO_WAYPOINT' if self.returning_to_waypoint else 'NAVIGATING'
        phase_name = (
            'RETURNING_TO_WAYPOINT' if self.returning_to_waypoint else 'NORMAL_WAYPOINT_NAVIGATION'
        )
        self._publish_status(
            state_name,
            f'Sending goal ({wp["x"]:.2f}, {wp["y"]:.2f}, yaw={wp["yaw_deg"]:.1f} deg)',
            phase=phase_name,
        )
        send_future = self.nav_client.send_goal_async(
            goal_msg, feedback_callback=self._feedback_cb
        )
        send_future.add_done_callback(self._goal_response_cb)

    def _feedback_cb(self, feedback_msg):
        feedback = feedback_msg.feedback
        self.distance_remaining = float(feedback.distance_remaining)
        p = feedback.current_pose.pose
        yaw = 2.0 * math.atan2(p.orientation.z, p.orientation.w)
        pose = (p.position.x, p.position.y, yaw)
        if self.last_pose is not None:
            moved = math.hypot(pose[0] - self.last_pose[0], pose[1] - self.last_pose[1])
            turned = abs(math.remainder(pose[2] - self.last_pose[2], 2.0 * math.pi))
            if moved < 0.05 and turned < 0.15:
                return
        self.last_pose = pose
        self.last_motion_mono = time.monotonic()

    def _goal_response_cb(self, future):
        try:
            goal_handle = future.result()
        except Exception as exc:
            self.goal_in_flight = False
            self.cancel_requested = False
            kind = self.active_goal_kind
            self.active_goal_kind = None
            if kind == 'survivor':
                self._handle_survivor_goal_failure(f'Goal send exception: {exc}')
            else:
                self._handle_goal_failure(f'Goal send exception: {exc}')
            return

        if not goal_handle or not goal_handle.accepted:
            self.goal_in_flight = False
            self.cancel_requested = False
            kind = self.active_goal_kind
            self.active_goal_kind = None
            if kind == 'survivor':
                self._handle_survivor_goal_failure(
                    'NavigateToPose survivor goal rejected by server'
                )
            else:
                self._handle_goal_failure('NavigateToPose goal rejected by server')
            return

        self.active_goal_handle = goal_handle
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._goal_result_cb)

        if self.paused or self.cancel_requested:
            self._request_cancel()
        else:
            state_name = (
                'SURVIVOR_NAVIGATING' if self.active_goal_kind == 'survivor' else 'NAVIGATING'
            )
            self._publish_status(state_name, 'Goal ACCEPTED by Nav2; waiting for result')

    def _restore_saved_waypoint_after_survivor(self, sid: str):
        restored_idx = (
            self.saved_waypoint_idx if self.saved_waypoint_idx is not None else self.current_idx
        )
        self.current_idx = restored_idx
        self.saved_waypoint_idx = None
        self.saved_completed = False
        self.active_survivor_goal = None
        self.returning_to_waypoint = True
        self.dwell_until_mono = time.monotonic() + self.dwell_sec
        self._publish_status(
            'RETURNING_TO_WAYPOINT',
            f'Completed {sid}; restoring waypoint index {self.current_idx}',
            phase='RETURNING_TO_WAYPOINT',
        )

    def _handle_survivor_goal_failure(self, reason: str):
        sid = self.active_survivor_goal['id'] if self.active_survivor_goal else 'survivor'
        self.active_survivor_goal = None
        if self.saved_waypoint_idx is not None:
            self.current_idx = self.saved_waypoint_idx
            self.saved_waypoint_idx = None
            self.saved_completed = False
        self.returning_to_waypoint = True
        if self.paused or self.ai_hold_active:
            self._publish_status(
                'PAUSED', f'Survivor {sid} goal stopped: {reason}; waypoint preserved'
            )
            return
        self._publish_status(
            'SURVIVOR_GOAL_FAILED',
            f'Survivor {sid} goal ended ({reason}); returning to saved waypoint',
            phase='RETURNING_TO_WAYPOINT',
        )

    def _goal_result_cb(self, future):
        kind = self.active_goal_kind
        self.goal_in_flight = False
        self.active_goal_handle = None
        self.active_goal_kind = None
        was_cancel_requested = self.cancel_requested
        self.cancel_requested = False

        try:
            wrapped = future.result()
            status = wrapped.status
            error_code = int(wrapped.result.error_code)
            error_msg = str(getattr(wrapped.result, 'error_msg', ''))
        except Exception as exc:
            if kind == 'survivor':
                self._handle_survivor_goal_failure(f'Result exception: {exc}')
            else:
                self._handle_goal_failure(f'Result exception: {exc}')
            return

        if kind == 'survivor':
            sid = self.active_survivor_goal['id'] if self.active_survivor_goal else 'survivor'
            if status == GoalStatus.STATUS_SUCCEEDED and error_code == 0:
                self.visited_survivor_ids.add(sid)
                self._publish_status(
                    'SURVIVOR_REACHED',
                    f'Reached {sid}; waypoint index {self.current_idx} preserved',
                    phase='SURVIVOR_REACHED',
                )
                self._restore_saved_waypoint_after_survivor(sid)
            elif self.paused or self.ai_hold_active:
                self.active_survivor_goal = None
                if self.saved_waypoint_idx is not None:
                    self.current_idx = self.saved_waypoint_idx
                    self.saved_waypoint_idx = None
                    self.saved_completed = False
                self._publish_status(
                    'PAUSED',
                    f'Survivor {sid} goal stopped while paused; press P when safe to resume',
                )
            else:
                self._handle_survivor_goal_failure(
                    f'status={status}, error_code={error_code} {error_msg}'.strip()
                )
            return

        wp = self.waypoints[self.current_idx]
        if status == GoalStatus.STATUS_SUCCEEDED and error_code == 0:
            self.retries_used = 0
            self.dwell_until_mono = time.monotonic() + self.dwell_sec
            self.returning_to_waypoint = False
            self._publish_status(
                'WAYPOINT_REACHED',
                f'Reached {wp["name"]} ({wp["x"]:.2f}, {wp["y"]:.2f}); '
                f'dwelling {self.dwell_sec:.1f}s',
            )
            self.current_idx += 1
            if (
                self.active_survivor_goal is not None
                and not self.goal_in_flight
                and not self.paused
                and not self.ai_hold_active
            ):
                self._send_survivor_goal(self.active_survivor_goal)
        elif self.paused:
            self._publish_status(
                'PAUSED',
                f'Goal stopped (status={status}); {wp["name"]} preserved. '
                'Press P when safe to resume',
            )
        elif status == GoalStatus.STATUS_CANCELED:
            self._publish_status(
                'CANCELED',
                f'Goal canceled at {wp["name"]}; same waypoint remains selected',
            )
            if (
                not was_cancel_requested
                and self.active_survivor_goal is not None
                and not self.goal_in_flight
                and not self.ai_hold_active
            ):
                self._send_survivor_goal(self.active_survivor_goal)
        else:
            self._handle_goal_failure(
                f'Goal ended with status={status}, error_code={error_code} {error_msg}'.strip()
            )

    def _handle_goal_failure(self, reason: str):
        wp = self.waypoints[self.current_idx]
        if self.paused:
            self._publish_status('PAUSED', f'{reason}; {wp["name"]} preserved')
            return
        self.bt_navigator_active = False
        if self.retries_used < self.max_retries:
            self.retries_used += 1
            self.dwell_until_mono = time.monotonic() + self.retry_delay
            self._publish_status(
                'RETRYING',
                f'{reason} — retry {self.retries_used}/{self.max_retries} for {wp["name"]}',
            )
        else:
            self.aborted = True
            self._publish_status(
                'FAILED',
                f'{reason} — exhausted retries for {wp["name"]}; fix the cause, '
                'then press P to retry this waypoint',
                phase='MISSION_ABORT',
            )

    def _report_if_blocked(self):
        now = time.monotonic()
        if now - self.last_report_mono < REPORT_PERIOD_SEC or self.completed:
            return
        self.last_report_mono = now
        log = self.get_logger()

        if not self.auto_start:
            log.warn('Not moving: auto_start is false')
        elif self.aborted:
            log.error('Not moving: mission FAILED; press P to retry the current waypoint')
        elif self.paused:
            hint = 'AI hold active' if self.ai_hold_active else 'press P to resume'
            log.warn(f'Not moving: paused by {self.pause_reason} ({hint})')
        elif self.goal_in_flight:
            if self.active_goal_handle is None:
                log.warn('Waiting for Nav2 to accept or reject the goal')
            elif now - self.last_motion_mono > STALL_SEC:
                log.warn(
                    'Goal accepted but pose is not changing. Check /cmd_vel_nav, '
                    '/cmd_vel_raw (mux), /cmd_vel (SafeStop) and the Gazebo bridge'
                )
            elif self.distance_remaining is not None:
                log.info(f'Distance remaining: {self.distance_remaining:.2f} m')
        elif not self.bt_navigator_active:
            log.warn('Waiting for /bt_navigator to be ACTIVE (check localization and TF)')
        elif not self.nav_client.server_is_ready():
            log.warn('Waiting for /navigate_to_pose action server')

    def _tick(self):
        self._report_if_blocked()

        if (
            self.paused
            and self.active_goal_handle is not None
            and time.monotonic() - self.cancel_sent_mono > CANCEL_RESEND_SEC
        ):
            self._request_cancel()

        if self.completed or self.aborted or not self.auto_start:
            return
        if self.paused:
            return
        if time.monotonic() < self.dwell_until_mono:
            return
        if self.goal_in_flight:
            return

        if self.active_survivor_goal is not None:
            if not self.bt_navigator_active:
                self._publish_status(
                    'WAITING_NAV2',
                    'Waiting for /bt_navigator lifecycle state ACTIVE before survivor goal...',
                )
                self._check_bt_navigator()
                return
            if not self.nav_client.server_is_ready():
                self._publish_status(
                    'WAITING_NAV2',
                    'Waiting for /navigate_to_pose action server before survivor goal...',
                )
                return
            self._send_survivor_goal(self.active_survivor_goal)
            return

        if self.current_idx >= len(self.waypoints):
            self.completed = True
            self.returning_to_waypoint = False
            self._publish_status(
                'MISSION_COMPLETE',
                f'All {len(self.waypoints)} waypoints completed',
                phase='MISSION_COMPLETE',
            )
            return

        if not self.bt_navigator_active:
            self._publish_status(
                'WAITING_NAV2',
                'Waiting for /bt_navigator lifecycle state ACTIVE...',
            )
            self._check_bt_navigator()
            return

        if not self.nav_client.server_is_ready():
            self._publish_status(
                'WAITING_NAV2',
                'Waiting for /navigate_to_pose action server...',
            )
            return

        self._send_current_waypoint()

    def cancel_active_goal(self, timeout_sec: float = 2.0):
        if not self.goal_in_flight or not rclpy.ok():
            return
        self.paused = True
        self._request_cancel()
        deadline = time.monotonic() + timeout_sec
        while rclpy.ok() and self.goal_in_flight and time.monotonic() < deadline:
            rclpy.spin_once(self, timeout_sec=0.1)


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
        try:
            node.cancel_active_goal()
            node.destroy_node()
        except (Exception, KeyboardInterrupt):
            pass
        if rclpy.ok():
            try:
                rclpy.shutdown()
            except Exception:
                pass


if __name__ == '__main__':
    main()
