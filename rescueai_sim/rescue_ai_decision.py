#!/usr/bin/env python3
"""AI perception & rescue decision node for RescueAI simulation."""

import json
import math
import signal
import time

from nav_msgs.msg import Odometry
import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image, LaserScan
from std_msgs.msg import String

try:
    from rclpy._rclpy_pybind11 import RCLError
except ImportError:  # pragma: no cover
    RCLError = RuntimeError

try:
    from rclpy.signals import SignalHandlerOptions
except ImportError:  # older ROS 2 distros
    SignalHandlerOptions = None

ALLOWED_SURVIVOR_IDS = {'survivor_1', 'survivor_2', 'survivor_3'}
SUPPORTED_SURVIVOR_FRAMES = {'map'}


def validate_survivor_detection(
    item: object,
    *,
    confidence_threshold: float,
    now_mono: float,
    max_age_sec: float = 10.0,
) -> tuple[bool, dict | None, str]:
    """Validate a candidate survivor detection from simulated/test input."""
    if not isinstance(item, dict):
        return False, None, 'detection is not an object'

    if item.get('identified') is not True:
        return False, None, 'candidate is not identified'

    raw_id = item.get('id')
    if not isinstance(raw_id, str) or raw_id not in ALLOWED_SURVIVOR_IDS:
        return False, None, f'invalid or unknown survivor id: {raw_id!r}'

    try:
        conf = float(item.get('confidence', math.nan))
    except (TypeError, ValueError):
        return False, None, 'invalid confidence value'
    if not math.isfinite(conf) or conf < float(confidence_threshold):
        return False, None, f'confidence {conf} below threshold {confidence_threshold}'

    if 'x' not in item or 'y' not in item or item['x'] is None or item['y'] is None:
        return False, None, 'missing x or y coordinate'
    try:
        x_val = float(item['x'])
        y_val = float(item['y'])
    except (TypeError, ValueError):
        return False, None, 'non-numeric x or y coordinate'
    if not (math.isfinite(x_val) and math.isfinite(y_val)):
        return False, None, 'non-finite x or y coordinate'

    frame_id = item.get('frame_id')
    if not isinstance(frame_id, str) or frame_id not in SUPPORTED_SURVIVOR_FRAMES:
        return False, None, f'unsupported or missing frame_id: {frame_id!r}'

    age_sec = 0.0
    if 'age_sec' in item and item['age_sec'] is not None:
        try:
            age_sec = float(item['age_sec'])
        except (TypeError, ValueError):
            return False, None, 'invalid age_sec'
        if not math.isfinite(age_sec) or age_sec < 0.0 or age_sec > max_age_sec:
            return False, None, f'stale or invalid age_sec: {age_sec}'
    elif 'timestamp_mono' in item and item['timestamp_mono'] is not None:
        try:
            ts = float(item['timestamp_mono'])
        except (TypeError, ValueError):
            return False, None, 'invalid timestamp_mono'
        if not math.isfinite(ts):
            return False, None, 'non-finite timestamp_mono'
        age_sec = now_mono - ts
        if age_sec < -1.0 or age_sec > max_age_sec:
            return False, None, f'stale detection (age={age_sec:.2f}s > {max_age_sec:.2f}s)'

    normalized = {
        'id': raw_id,
        'confidence': round(min(1.0, max(0.0, conf)), 3),
        'identified': True,
        'x': x_val,
        'y': y_val,
        'frame_id': frame_id,
        'source': 'simulated_test_input',
        'cue': str(item.get('cue', 'simulated_test_signature')),
    }
    if 'yaw_deg' in item and item['yaw_deg'] is not None:
        try:
            yaw_val = float(item['yaw_deg'])
            if math.isfinite(yaw_val):
                normalized['yaw_deg'] = yaw_val
        except (TypeError, ValueError):
            pass

    return True, normalized, 'valid'


class RescueAIDecisionNode(Node):
    """Evaluates disaster hazards and survivor cues, then emits rescue decisions."""

    def __init__(self) -> None:
        super().__init__('rescue_ai_decision')

        self.declare_parameter('hazard_min_clearance_m', 0.85)
        self.declare_parameter('front_half_angle_deg', 30.0)
        self.declare_parameter('survivor_confidence_threshold', 0.65)
        self.declare_parameter('decision_rate_hz', 2.0)
        self.declare_parameter('scan_timeout_sec', 3.0)
        self.declare_parameter('detection_ttl_sec', 10.0)

        self.scan_timeout_sec = max(0.1, float(self.get_parameter('scan_timeout_sec').value))
        self.detection_ttl_sec = max(0.5, float(self.get_parameter('detection_ttl_sec').value))
        self.last_scan_time = None
        self.scan_valid = False

        self.hazard_min_clearance_m = float(self.get_parameter('hazard_min_clearance_m').value)
        self.survivor_confidence_threshold = float(
            self.get_parameter('survivor_confidence_threshold').value
        )
        rate_hz = max(0.5, float(self.get_parameter('decision_rate_hz').value))

        self.min_range_m = math.inf
        self.hazard_latched = False
        self.hazard_clear_since = None
        self.hazard_recovery_clearance_m = max(self.hazard_min_clearance_m + 0.15, 1.0)
        self.hazard_recovery_duration_sec = 1.5
        self.rover_pose = {'x': 0.0, 'y': 0.0}
        self.mission_state = 'UNKNOWN'
        self.mission_waypoint = ''
        self.last_image_meta = {'width': 0, 'height': 0, 'encoding': 'none', 'mean_luma': 0.0}
        self.simulated_detections = []
        self.sim_detections_until = 0.0
        self.sim_detections_received_mono = None

        self.create_subscription(LaserScan, '/scan', self._on_scan, 10)
        self.create_subscription(Odometry, '/odom', self._on_odom, 10)
        self.create_subscription(Image, '/camera/image_raw', self._on_image, 10)
        self.create_subscription(String, '/rescue_mission/status', self._on_mission_status, 10)
        self.create_subscription(
            String, '/rescue_ai/simulated_detections', self._on_sim_detections, 10
        )

        self.decision_pub = self.create_publisher(String, '/rescue_ai/decision', 10)
        self.timer = self.create_timer(1.0 / rate_hz, self._evaluate_and_publish)

        self.get_logger().info(
            'rescue_ai_decision started: listening to /camera/image_raw, /scan, '
            '/odom, /rescue_mission/status'
        )

    def _on_scan(self, msg: LaserScan) -> None:
        self.last_scan_time = time.monotonic()

        if not msg.ranges or not math.isfinite(msg.angle_increment) or msg.angle_increment == 0.0:
            self.scan_valid = False
            self.min_range_m = math.inf
            return

        half_angle = math.radians(float(self.get_parameter('front_half_angle_deg').value))

        r_min = msg.range_min if math.isfinite(msg.range_min) and msg.range_min > 0.0 else 0.01
        r_max = msg.range_max if math.isfinite(msg.range_max) and msg.range_max > r_min else 50.0

        valid_front = []
        angle = float(msg.angle_min)

        for distance in msg.ranges:
            if -half_angle <= angle <= half_angle:
                if math.isinf(distance) and distance > 0:
                    valid_front.append(r_max)
                elif math.isfinite(distance) and r_min <= distance <= r_max:
                    valid_front.append(distance)

            angle += msg.angle_increment

        self.scan_valid = bool(valid_front)
        self.min_range_m = min(valid_front) if valid_front else math.inf

    def _on_odom(self, msg: Odometry) -> None:
        pos = msg.pose.pose.position
        self.rover_pose = {
            'x': round(float(pos.x), 3),
            'y': round(float(pos.y), 3),
        }

    def _on_image(self, msg: Image) -> None:
        data = msg.data
        sample_step = max(1, len(data) // 2000)
        samples = data[::sample_step]
        mean_luma = (sum(samples) / len(samples) / 255.0) if samples else 0.0
        self.last_image_meta = {
            'width': int(msg.width),
            'height': int(msg.height),
            'encoding': str(msg.encoding),
            'mean_luma': round(mean_luma, 3),
        }

    def _on_mission_status(self, msg: String) -> None:
        try:
            payload = json.loads(msg.data)
            if isinstance(payload, dict):
                self.mission_state = str(payload.get('state', self.mission_state))
                self.mission_waypoint = str(
                    payload.get('waypoint_name', payload.get('waypoint', self.mission_waypoint))
                )
        except json.JSONDecodeError:
            pass

    def _on_sim_detections(self, msg: String) -> None:
        try:
            parsed = json.loads(msg.data)
            if isinstance(parsed, list):
                now = time.monotonic()
                self.simulated_detections = parsed
                self.sim_detections_received_mono = now
                self.sim_detections_until = now + self.detection_ttl_sec
        except json.JSONDecodeError:
            self.get_logger().warn('Ignoring malformed JSON on /rescue_ai/simulated_detections')

    def _detect_survivors(self) -> tuple[list[dict], list[dict]]:
        now = time.monotonic()
        if now > self.sim_detections_until:
            self.simulated_detections = []
            self.sim_detections_received_mono = None

        reported_cues = []
        validated_survivors = []
        batch_age = (
            max(0.0, now - self.sim_detections_received_mono)
            if self.sim_detections_received_mono is not None
            else math.inf
        )

        for item in self.simulated_detections:
            enriched = dict(item) if isinstance(item, dict) else {}
            if (
                'age_sec' not in enriched
                and 'timestamp_mono' not in enriched
                and math.isfinite(batch_age)
            ):
                enriched['age_sec'] = batch_age

            ok, valid_det, reason = validate_survivor_detection(
                enriched,
                confidence_threshold=self.survivor_confidence_threshold,
                now_mono=now,
                max_age_sec=self.detection_ttl_sec,
            )
            if ok and valid_det is not None:
                validated_survivors.append(valid_det)
                reported_cues.append(valid_det)
            elif isinstance(item, dict):
                reported_cues.append(
                    {
                        'id': str(item.get('id', 'INVALID_CANDIDATE')),
                        'confidence': float(item.get('confidence', 0.0))
                        if isinstance(item.get('confidence'), (int, float))
                        else 0.0,
                        'cue': str(item.get('cue', 'simulated_test_input')),
                        'identified': bool(item.get('identified') is True),
                        'validation_status': f'rejected: {reason}',
                    }
                )

        if not validated_survivors and self.last_image_meta['width'] > 0:
            luma = self.last_image_meta['mean_luma']
            if 0.25 <= luma <= 0.85:
                reported_cues.append(
                    {
                        'id': 'SCAN-CANDIDATE-0',
                        'confidence': 0.50,
                        'cue': 'camera_frame_active',
                        'identified': False,
                        'validation_status': 'rejected: uncalibrated_camera_fallback',
                    }
                )

        validated_survivors.sort(key=lambda s: s['confidence'], reverse=True)
        return reported_cues, validated_survivors

    def _assess_disaster_hazard(self) -> dict:
        scan_stale = (
            self.last_scan_time is None
            or time.monotonic() - self.last_scan_time > self.scan_timeout_sec
        )

        if scan_stale or not self.scan_valid:
            self.hazard_clear_since = None
            return {
                'severity': 'UNKNOWN',
                'min_clearance_m': None,
                'reason': 'LiDAR data missing, invalid, or stale',
            }

        clearance = None if not math.isfinite(self.min_range_m) else round(self.min_range_m, 3)

        if clearance is not None and clearance < self.hazard_min_clearance_m:
            self.hazard_latched = True
            self.hazard_clear_since = None

        if self.hazard_latched:
            now = time.monotonic()
            if clearance is not None and clearance >= self.hazard_recovery_clearance_m:
                if self.hazard_clear_since is None:
                    self.hazard_clear_since = now
                elif now - self.hazard_clear_since >= self.hazard_recovery_duration_sec:
                    self.hazard_latched = False
                    self.hazard_clear_since = None
            else:
                self.hazard_clear_since = None

        if self.hazard_latched:
            severity = 'HIGH'
            reason = (
                f'Hazard hold active; recovery requires clearance >= '
                f'{self.hazard_recovery_clearance_m:.2f}m for '
                f'{self.hazard_recovery_duration_sec:.1f}s '
                f'(current: {clearance}m)'
            )
        elif clearance is not None and clearance < self.hazard_min_clearance_m * 1.6:
            severity = 'MEDIUM'
            reason = f'Tight clearance at {clearance:.2f}m'
        else:
            severity = 'LOW'
            reason = 'Clear corridor'

        return {
            'severity': severity,
            'min_clearance_m': clearance,
            'reason': reason,
        }

    def _evaluate_and_publish(self) -> None:
        hazard = self._assess_disaster_hazard()
        survivors, confirmed = self._detect_survivors()

        if hazard['severity'] == 'HIGH':
            action = 'HOLD_HAZARD'
            target_id = None
            target_survivor = None
            rationale = hazard['reason']
        elif hazard['severity'] == 'UNKNOWN':
            action = 'HOLD_SENSOR'
            target_id = None
            target_survivor = None
            rationale = hazard['reason']
        elif confirmed:
            top = confirmed[0]
            action = 'PRIORITIZE_SURVIVOR'
            target_id = top['id']
            target_survivor = top
            rationale = (
                f'Confirmed survivor {top["id"]} (conf={top["confidence"]:.2f}) '
                f'at ({top["x"]:.2f}, {top["y"]:.2f}) [{top["frame_id"]}] '
                f'with {hazard["severity"]} hazard'
            )
        elif self.mission_state in {'NAVIGATING', 'SURVIVOR_NAVIGATING', 'RETURNING_TO_WAYPOINT'}:
            action = 'CONTINUE_MISSION'
            target_id = None
            target_survivor = None
            rationale = (
                f'Proceeding with {self.mission_waypoint or "waypoint"} '
                f'with {hazard["severity"]} hazard'
            )
        else:
            action = 'SCAN_SECTOR'
            target_id = None
            target_survivor = None
            rationale = f'Monitoring sector at ({self.rover_pose["x"]}, {self.rover_pose["y"]})'

        payload = {
            'decision': action,
            'target_survivor_id': target_id,
            'target_survivor': target_survivor,
            'rationale': rationale,
            'hazard': hazard,
            'survivors': survivors,
            'rover_pose': self.rover_pose,
            'mission_state': self.mission_state,
            'camera': self.last_image_meta,
        }

        out = String()
        out.data = json.dumps(payload)
        self.decision_pub.publish(out)

        self.get_logger().info(
            f'[{action}] hazard={hazard["severity"]} '
            f'survivors={len(confirmed)} confirmed at {self.rover_pose}'
        )


def _install_sigint_handler() -> None:
    def _handle_sigint(signum, frame):  # noqa: ARG001
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _handle_sigint)


def main(args=None) -> None:
    _install_sigint_handler()
    init_kwargs = {'args': args}
    if SignalHandlerOptions is not None:
        init_kwargs['signal_handler_options'] = SignalHandlerOptions.NO

    rclpy.init(**init_kwargs)
    node = RescueAIDecisionNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException, RCLError):
        pass
    finally:
        try:
            node.destroy_node()
        except Exception:  # pragma: no cover
            pass
        try:
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:  # pragma: no cover
            pass


if __name__ == '__main__':
    main()
