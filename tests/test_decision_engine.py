"""Unit tests for the multi-frame RecognitionDecisionEngine."""

import unittest

from face_utils.decision_engine import RecognitionDecisionEngine


def _make_match(student_id, name, distance, margin):
    return {
        "student_id": student_id,
        "name": name,
        "distance": distance,
        "margin": margin,
    }


class TestRecognitionDecisionEngine(unittest.TestCase):
    def setUp(self):
        self.engine = RecognitionDecisionEngine(
            max_distance=0.50,
            min_margin=0.08,
            confirmation_frames=3,
            reset_after_misses=2,
        )

    def test_three_consecutive_valid_matches_confirm(self):
        seq = [
            _make_match("A24AID07", "SHAMEER", 0.30, 0.25),
            _make_match("A24AID07", "SHAMEER", 0.28, 0.30),
            _make_match("A24AID07", "SHAMEER", 0.25, 0.35),
        ]
        statuses = [self.engine.update(m)["status"] for m in seq]
        self.assertEqual(statuses, ["CANDIDATE", "CANDIDATE", "CONFIRMED"])

    def test_high_distance_rejected(self):
        statuses = [
            self.engine.update(_make_match("A24AID07", "SHAMEER", 0.51, 0.30))["status"],
            self.engine.update(_make_match("A24AID07", "SHAMEER", 0.55, 0.35))["status"],
        ]
        self.assertEqual(statuses, ["UNKNOWN", "UNKNOWN"])

    def test_small_margin_rejected(self):
        statuses = [
            self.engine.update(_make_match("A24AID07", "SHAMEER", 0.35, 0.07))["status"],
            self.engine.update(_make_match("A24AID07", "SHAMEER", 0.30, 0.04))["status"],
        ]
        self.assertEqual(statuses, ["UNKNOWN", "UNKNOWN"])

    def test_unknown_person_stays_unknown(self):
        seq = [
            _make_match("A24AID03", "KODEESWARAN", 0.56, 0.02),
            _make_match("A24AID06", "MOHAMMED SHAFIULLAH", 0.57, 0.01),
            _make_match("A24AID07", "SHAMEER", 0.58, 0.01),
        ]
        self.assertTrue(all(self.engine.update(m)["status"] == "UNKNOWN" for m in seq))

    def test_wrong_identity_resets_streak(self):
        seq = [
            _make_match("A24AID07", "SHAMEER", 0.30, 0.25),
            _make_match("A24AID07", "SHAMEER", 0.28, 0.30),
            _make_match("A24AID06", "MOHAMMED SHAFIULLAH", 0.3671, 0.1794),
            _make_match("A24AID07", "SHAMEER", 0.27, 0.32),
            _make_match("A24AID07", "SHAMEER", 0.25, 0.35),
            _make_match("A24AID07", "SHAMEER", 0.24, 0.37),
        ]
        statuses = [self.engine.update(m)["status"] for m in seq]
        self.assertEqual(
            statuses,
            ["CANDIDATE", "CANDIDATE", "CANDIDATE", "CANDIDATE", "CANDIDATE", "CONFIRMED"],
        )

    def test_identity_switch_requires_reconfirmation(self):
        seq = [
            _make_match("A24AID07", "SHAMEER", 0.28, 0.25),
            _make_match("A24AID07", "SHAMEER", 0.27, 0.30),
            _make_match("A24AID07", "SHAMEER", 0.25, 0.35),
            _make_match("A24AID06", "MOHAMMED SHAFIULLAH", 0.30, 0.25),
            _make_match("A24AID06", "MOHAMMED SHAFIULLAH", 0.28, 0.30),
            _make_match("A24AID06", "MOHAMMED SHAFIULLAH", 0.26, 0.35),
        ]
        statuses = [self.engine.update(m)["status"] for m in seq]
        self.assertEqual(
            statuses,
            ["CANDIDATE", "CANDIDATE", "CONFIRMED", "CANDIDATE", "CANDIDATE", "CONFIRMED"],
        )


if __name__ == "__main__":
    unittest.main()
