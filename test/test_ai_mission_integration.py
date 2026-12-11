import json
import math
import time
import unittest

from action_msgs.msg import GoalStatus
import rclpy
from rescueai_sim.rescue_ai_decision import validate_survivor_detection
from rescueai_sim.rescue_mission_runner import RescueMissionRunner
from std_msgs.msg import Int32, String


class _FakeGoalHandle:
    def __init__(self, goal_id: int, accepted: bool = True):
        self.goal_id = goal_id
        self.accepted = accepted
        self.cancel_called = False
        self._result_cbs = []

    def get_result_async(self):
        return _FakeFuture(self._result_cbs)

    def cancel_goal_async(self):
        self.cancel_called = True
        fut = _FakeFuture()
        fut.set_result(_FakeCancelResponse(goals_canceling=[self.goal_id]))
        return fut


class _FakeCancelResponse:
    def __init__(self, goals_canceling):
        self.goals_canceling = goals_canceling


class _FakeGoalResult:
    def __init__(self, status, error_code=0, error_msg=''):
        self.status = status
        self.result = type('R', (), {'error_code': error_code, 'error_msg': error_msg})()


class _FakeFuture:
    def __init__(self, done_cbs=None):
        self._done_cbs = done_cbs if done_cbs is not None else []
        self._result = None
        self._done = False

    def add_done_callback(self, cb):
        self._done_cbs.append(cb)
        if self._done:
            cb(self)

    def set_result(self, val):
        self._result = val
        self._done = True
        for cb in list(self._done_cbs):
            cb(self)

    def result(self):
        return self._result


class _FakeNavActionClient:
    def __init__(self):
        self.ready = True
        self.sent_goals = []
        self._counter = 0

    def server_is_ready(self):
        return self.ready

    def send_goal_async(self, goal_msg, feedback_callback=None):
        self._counter += 1
        handle = _FakeGoalHandle(self._counter, accepted=True)
        fut = _FakeFuture()
        self.sent_goals.append(
            {
                'id': self._counter,
                'goal': goal_msg,
                'handle': handle,
                'future': fut,
            }
        )
        return fut


class TestAIMissionIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not rclpy.ok():
            rclpy.init()

    @classmethod
    def tearDownClass(cls):
        if rclpy.ok():
            rclpy.shutdown()

    def setUp(self):
        self.runner = RescueMissionRunner()
        self.runner.bt_navigator_active = True
        self.fake_nav = _FakeNavActionClient()
        self.runner.nav_client = self.fake_nav
        self.published_status = []
        orig_pub = self.runner.status_pub.publish

        def _capture_status(msg):
            orig_pub(msg)
            self.published_status.append(json.loads(msg.data))

        self.runner.status_pub.publish = _capture_status

    def tearDown(self):
        self.runner.destroy_node()

    def _valid_item(
        self, sid='survivor_1', x=1.5, y=-0.75, conf=0.9, identified=True, frame='map', age=0.1
    ):
        return {
            'id': sid,
            'confidence': conf,
            'identified': identified,
            'x': x,
            'y': y,
            'frame_id': frame,
            'age_sec': age,
        }

    def test_detection_validation_cases(self):
        now = time.monotonic()

        ok, norm, _ = validate_survivor_detection(
            self._valid_item(), confidence_threshold=0.65, now_mono=now
        )
        self.assertTrue(ok)
        self.assertEqual(norm['id'], 'survivor_1')

        ok, _, _ = validate_survivor_detection(
            {
                'id': 'survivor_1',
                'confidence': 0.9,
                'identified': True,
                'x': 1.0,
                'frame_id': 'map',
            },
            confidence_threshold=0.65,
            now_mono=now,
        )
        self.assertFalse(ok)

        for bad_val in (math.nan, math.inf, -math.inf):
            ok, _, _ = validate_survivor_detection(
                self._valid_item(x=bad_val), confidence_threshold=0.65, now_mono=now
            )
            self.assertFalse(ok)

        ok, _, _ = validate_survivor_detection(
            self._valid_item(conf=0.50), confidence_threshold=0.65, now_mono=now
        )
        self.assertFalse(ok)

        ok, _, _ = validate_survivor_detection(
            self._valid_item(identified=False), confidence_threshold=0.65, now_mono=now
        )
        self.assertFalse(ok)

        ok, _, _ = validate_survivor_detection(
            self._valid_item(sid='SURV-99'), confidence_threshold=0.65, now_mono=now
        )
        self.assertFalse(ok)

        ok, _, _ = validate_survivor_detection(
            self._valid_item(age=60.0), confidence_threshold=0.65, now_mono=now, max_age_sec=10.0
        )
        self.assertFalse(ok)

        ok, _, _ = validate_survivor_detection(
            self._valid_item(frame='gazebo_world'), confidence_threshold=0.65, now_mono=now
        )
        self.assertFalse(ok)

    def test_survivor_prioritization_restores_waypoint_and_blocks_duplicates(self):
        self.runner._send_current_waypoint()
        self.assertEqual(self.runner.current_idx, 0)
        self.assertEqual(len(self.fake_nav.sent_goals), 1)

        decision_msg = String()
        decision_msg.data = json.dumps(
            {
                'decision': 'PRIORITIZE_SURVIVOR',
                'target_survivor_id': 'survivor_1',
                'target_survivor': self._valid_item('survivor_1', 2.1, 1.4),
            }
        )
        self.runner._ai_decision_cb(decision_msg)
        self.runner._ai_decision_cb(decision_msg)

        wp_goal = self.fake_nav.sent_goals[0]
        wp_goal['future'].set_result(wp_goal['handle'])
        wp_goal['handle'].get_result_async().set_result(
            _FakeGoalResult(GoalStatus.STATUS_CANCELED, 0)
        )
        self.runner._tick()

        surv_goal = self.fake_nav.sent_goals[-1]
        surv_goal['future'].set_result(surv_goal['handle'])
        result_fut = surv_goal['handle'].get_result_async()
        result_fut.set_result(_FakeGoalResult(GoalStatus.STATUS_SUCCEEDED, 0))

        self.assertEqual(self.runner.current_idx, 0)
        self.assertTrue(self.runner.returning_to_waypoint)
        self.assertIn('survivor_1', self.runner.visited_survivor_ids)

    def test_invalid_survivor_generates_no_goal(self):
        decision_msg = String()
        decision_msg.data = json.dumps(
            {
                'decision': 'PRIORITIZE_SURVIVOR',
                'target_survivor_id': 'survivor_1',
                'target_survivor': self._valid_item('survivor_1', math.nan, 1.0),
            }
        )
        self.runner._ai_decision_cb(decision_msg)
        self.assertEqual(len(self.fake_nav.sent_goals), 0)
        self.assertIsNone(self.runner.active_survivor_goal)

    def test_ai_hold_cancels_survivor_goal_and_requires_operator_p(self):
        self.runner.active_survivor_goal = self._valid_item('survivor_2', 1.0, 1.0)
        self.runner._send_survivor_goal(self.runner.active_survivor_goal)
        surv_goal = self.fake_nav.sent_goals[-1]
        surv_goal['future'].set_result(surv_goal['handle'])

        hold_msg = String()
        hold_msg.data = json.dumps({'decision': 'HOLD_HAZARD', 'rationale': 'obstacle'})
        self.runner._ai_decision_cb(hold_msg)
        self.assertTrue(self.runner.paused)
        self.assertTrue(self.runner.ai_hold_active)
        self.assertTrue(surv_goal['handle'].cancel_called)

        clear_msg = String()
        clear_msg.data = json.dumps({'decision': 'CONTINUE_MISSION', 'rationale': 'clear'})
        self.runner._ai_decision_cb(clear_msg)
        self.assertTrue(self.runner.paused)
        self.assertFalse(self.runner.ai_hold_active)

        key_p = Int32()
        key_p.data = 112
        self.runner._key_cb(key_p)
        self.assertFalse(self.runner.paused)

    def test_manual_override_and_mission_completion(self):
        key_j = Int32()
        key_j.data = 106
        self.runner._key_cb(key_j)
        self.assertTrue(self.runner.paused)
        self.assertEqual(self.runner.pause_reason, 'manual')

        key_p = Int32()
        key_p.data = 112
        self.runner._key_cb(key_p)
        self.assertFalse(self.runner.paused)

        self.runner.current_idx = len(self.runner.waypoints)
        self.runner._tick()
        self.assertTrue(self.runner.completed)
        self.assertEqual(self.published_status[-1]['state'], 'MISSION_COMPLETE')


if __name__ == '__main__':
    unittest.main()
