#!/usr/bin/env python3
"""AI perception & rescue decision node for RescueAI simulation."""

import json
import math
import signal
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from nav_msgs.msg import Odometry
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


class RescueAIDecisionNode(Node):
    """Evaluates disaster hazards and survivor cues, then emits rescue decisions."""

    def __init__(self) -> None:
        super().__init__("rescue_ai_decision")

        self.declare_parameter("hazard_min_clearance_m", 0.85)
        self.declare_parameter("front_half_angle_deg", 30.0)
        self.declare_parameter("survivor_confidence_threshold", 0.65)
        self.declare_parameter("decision_rate_hz", 2.0)
        self.declare_parameter("scan_timeout_sec", 1.0)

        self.scan_timeout_sec = max(
            0.1, float(self.get_parameter("scan_timeout_sec").value)
        )
        self.last_scan_time = None
        self.scan_valid = False

        self.hazard_min_clearance_m = float(
            self.get_parameter("hazard_min_clearance_m").value
        )
        self.survivor_confidence_threshold = float(
            self.get_parameter("survivor_confidence_threshold").value
        )
        rate_hz = max(0.5, float(self.get_parameter("decision_rate_hz").value))

        self.min_range_m = math.inf
        self.rover_pose = {"x": 0.0, "y": 0.0}
        self.mission_state = "UNKNOWN"
        self.mission_waypoint = ""
        self.last_image_meta = {"width": 0, "height": 0, "encoding": "none", "mean_luma": 0.0}
        self.simulated_detections = []
        self.sim_detections_until = 0.0

        self.create_subscription(LaserScan, "/scan", self._on_scan, 10)
        self.create_subscription(Odometry, "/odom", self._on_odom, 10)
        self.create_subscription(Image, "/camera/image_raw", self._on_image, 10)
        self.create_subscription(String, "/rescue_mission/status", self._on_mission_status, 10)
        self.create_subscription(
            String, "/rescue_ai/simulated_detections", self._on_sim_detections, 10
        )

        self.decision_pub = self.create_publisher(String, "/rescue_ai/decision", 10)
        self.timer = self.create_timer(1.0 / rate_hz, self._evaluate_and_publish)

        self.get_logger().info(
            "rescue_ai_decision started: listening to /camera/image_raw, /scan, /odom, /rescue_mission/status"
        )

    def _on_scan(self, msg: LaserScan) -> None:
        self.last_scan_time = time.monotonic()

        if (
            not msg.ranges
            or not math.isfinite(msg.angle_increment)
            or msg.angle_increment == 0.0
        ):
            self.scan_valid = False
            self.min_range_m = math.inf
            return

        half_angle = math.radians(
            float(self.get_parameter("front_half_angle_deg").value)
        )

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
            "x": round(float(pos.x), 3),
            "y": round(float(pos.y), 3),
        }

    def _on_image(self, msg: Image) -> None:
        data = msg.data
        sample_step = max(1, len(data) // 2000)
        samples = data[::sample_step]
        mean_luma = (sum(samples) / len(samples) / 255.0) if samples else 0.0
        self.last_image_meta = {
            "width": int(msg.width),
            "height": int(msg.height),
            "encoding": str(msg.encoding),
            "mean_luma": round(mean_luma, 3),
        }

    def _on_mission_status(self, msg: String) -> None:
        try:
            payload = json.loads(msg.data)
            if isinstance(payload, dict):
                self.mission_state = str(payload.get("state", self.mission_state))
                self.mission_waypoint = str(
                    payload.get("waypoint_name", payload.get("waypoint", self.mission_waypoint))
                )
        except json.JSONDecodeError:
            pass

    def _on_sim_detections(self, msg: String) -> None:
        try:
            parsed = json.loads(msg.data)
            if isinstance(parsed, list):
                self.simulated_detections = parsed
                self.sim_detections_until = time.monotonic() + 10.0
        except json.JSONDecodeError:
            self.get_logger().warn("Ignoring malformed JSON on /rescue_ai/simulated_detections")

    def _detect_survivors(self) -> list[dict]:
        now = time.monotonic()
        if now > self.sim_detections_until:
            self.simulated_detections = []

        survivors = []
        for idx, item in enumerate(self.simulated_detections):
            if not isinstance(item, dict):
                continue
            conf = float(item.get("confidence", 0.0))
            if conf >= self.survivor_confidence_threshold:
                survivors.append({
                    "id": str(item.get("id", f"SURV-{idx + 1}")),
                    "confidence": round(min(1.0, max(0.0, conf)), 3),
                    "cue": str(item.get("cue", "simulated_signature")),
                    "identified": True,
                })

        # Fallback lightweight visual check when camera frame is present
        if not survivors and self.last_image_meta["width"] > 0:
            luma = self.last_image_meta["mean_luma"]
            if 0.25 <= luma <= 0.85:
                survivors.append({
                    "id": "SCAN-CANDIDATE-0",
                    "confidence": 0.50,
                    "cue": "camera_frame_active",
                    "identified": False,
                })

        survivors.sort(key=lambda s: s["confidence"], reverse=True)
        return survivors

    def _assess_disaster_hazard(self) -> dict:
        scan_stale = (
            self.last_scan_time is None
            or time.monotonic() - self.last_scan_time > self.scan_timeout_sec
        )

        if scan_stale or not self.scan_valid:
            return {
                "severity": "UNKNOWN",
                "min_clearance_m": None,
                "reason": "LiDAR data missing, invalid, or stale",
            }

        clearance = None if not math.isfinite(self.min_range_m) else round(self.min_range_m, 3)
        if clearance is not None and clearance < self.hazard_min_clearance_m:
            severity = "HIGH"
            reason = f"Close obstacle/debris at {clearance:.2f}m (< {self.hazard_min_clearance_m:.2f}m)"
        elif clearance is not None and clearance < self.hazard_min_clearance_m * 1.6:
            severity = "MEDIUM"
            reason = f"Tight clearance at {clearance:.2f}m"
        else:
            severity = "LOW"
            reason = "Clear corridor"

        return {
            "severity": severity,
            "min_clearance_m": clearance,
            "reason": reason,
        }

    def _evaluate_and_publish(self) -> None:
        hazard = self._assess_disaster_hazard()
        survivors = self._detect_survivors()
        confirmed = [s for s in survivors if s["identified"]]

        if hazard["severity"] == "HIGH":
            action = "HOLD_HAZARD"
            target_id = None
            rationale = hazard["reason"]
        elif hazard["severity"] == "UNKNOWN":
            action = "HOLD_SENSOR"
            target_id = None
            rationale = hazard["reason"]
        elif confirmed:
            top = confirmed[0]
            action = "PRIORITIZE_SURVIVOR"
            target_id = top["id"]
            rationale = f"Confirmed survivor {top['id']} (conf={top['confidence']:.2f}) with {hazard['severity']} hazard"
        elif self.mission_state == "NAVIGATING":
            action = "CONTINUE_MISSION"
            target_id = None
            rationale = f"Proceeding to {self.mission_waypoint or 'waypoint'} with {hazard['severity']} hazard"
        else:
            action = "SCAN_SECTOR"
            target_id = None
            rationale = f"Monitoring sector at ({self.rover_pose['x']}, {self.rover_pose['y']})"

        payload = {
            "decision": action,
            "target_survivor_id": target_id,
            "rationale": rationale,
            "hazard": hazard,
            "survivors": survivors,
            "rover_pose": self.rover_pose,
            "mission_state": self.mission_state,
            "camera": self.last_image_meta,
        }

        out = String()
        out.data = json.dumps(payload)
        self.decision_pub.publish(out)

        self.get_logger().info(
            f"[{action}] hazard={hazard['severity']} survivors={len(confirmed)} confirmed at {self.rover_pose}"
        )


def _install_sigint_handler() -> None:
    def _handle_sigint(signum, frame):  # noqa: ARG001
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, _handle_sigint)


def main(args=None) -> None:
    _install_sigint_handler()
    init_kwargs = {"args": args}
    if SignalHandlerOptions is not None:
        init_kwargs["signal_handler_options"] = SignalHandlerOptions.NO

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


if __name__ == "__main__":
    main()
