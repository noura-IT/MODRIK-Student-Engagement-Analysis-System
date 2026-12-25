"""Unit and integration tests for the Phase 3 recommendation-engine prototype.
Run from this folder:  python -m unittest -v test_engine
The dataset-based tests are skipped if the primary dataset is not present (path: dataset.DEFAULT_PATH or
environment variable MODRIK_DATASET)."""
import os, sys, unittest
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scoring, rules, tracking, dataset  # noqa: E402

T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
DAY = timedelta(days=1)


def rec(a, p, h, sid="T1", comps=None):
    return {"student_id": sid, "attendance": a, "total_score": p, "study_hours": h, "components": comps}


def scored(a, p, h, **kw):
    return scoring.score_student(rec(a, p, h, **kw))


def ids(recs):
    return [r["rule_id"] for r in recs]


class ScoringTests(unittest.TestCase):
    def test_formula_on_known_student_values(self):
        # S1000 in the dataset: 97.36 / 59.8865 / 10.3 h
        s = scored(97.36, 59.8865, 10.3)
        self.assertAlmostEqual(s["study"], 34.3333333, places=6)
        self.assertEqual(s["engagement"], 69.77)
        self.assertEqual(s["level"], "Medium")

    def test_equal_weights_config_reproduces_v1(self):
        s = scoring.score_student(rec(97.36, 59.8865, 10.3), {"weights": {"attendance": 1 / 3, "academic": 1 / 3, "study": 1 / 3}})
        self.assertEqual(s["engagement"], 63.86)

    def test_round_half_up(self):
        self.assertEqual(scoring.round2(59.995), 60.0)
        self.assertEqual(scoring.round2(79.995), 80.0)
        self.assertEqual(scoring.round2(59.994), 59.99)

    def test_level_boundaries(self):
        self.assertEqual(scoring.engagement_level(59.99), "Low")
        self.assertEqual(scoring.engagement_level(60.0), "Medium")
        self.assertEqual(scoring.engagement_level(79.99), "Medium")
        self.assertEqual(scoring.engagement_level(80.0), "High")
        self.assertEqual(scoring.engagement_level(scoring.round2(59.995)), "Medium")

    def test_study_cap_and_flag(self):
        self.assertEqual(scoring.study_commitment(45), (100.0, True))
        self.assertEqual(scoring.study_commitment(30), (100.0, False))
        self.assertEqual(scoring.study_commitment(15), (50.0, False))

    def test_invalid_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            scoring.score_student({"student_id": "X", "attendance": None, "total_score": 70, "study_hours": 10})
        with self.assertRaises(ValueError):
            scoring.score_student({"student_id": "X", "attendance": "abc", "total_score": 70, "study_hours": 10})
        with self.assertRaises(ValueError):
            scoring.score_student(rec(101, 70, 10))
        with self.assertRaises(ValueError):
            scoring.score_student(rec(80, 70, -1))
        with self.assertRaises(ValueError):
            scoring.score_student(rec(80, 70, 10), {"weights": {"attendance": 0.5, "academic": 0.5, "study": 0.5}})


class RuleTests(unittest.TestCase):
    def test_no_concern_medium_gives_nothing(self):
        self.assertEqual(rules.evaluate(scored(70, 70, 21)), [])

    def test_threshold_is_strict(self):
        self.assertNotIn("ATT_LOW", ids(rules.evaluate(scored(60.0, 70, 21))))
        r = rules.evaluate(scored(59.99, 70, 21))
        self.assertIn("ATT_LOW", ids(r))
        self.assertEqual([x for x in r if x["rule_id"] == "ATT_LOW"][0]["gap"], 0.01)

    def test_low_level_always_gets_level_low(self):
        s = scored(62, 61, 12)              # study 40 -> 57.2 Low
        self.assertEqual(s["level"], "Low")
        r = rules.evaluate(s)
        self.assertIn("LEVEL_LOW", ids(r))
        self.assertIn("STUDY_LOW", ids(r))
        self.assertTrue(all(x["priority"] == 1 for x in r))
        self.assertIn("study commitment", [x for x in r if x["rule_id"] == "LEVEL_LOW"][0]["reason"])

    def test_low_without_dimension_concern_still_explained(self):
        r = rules.evaluate(scored(62, 61, 12), {"thresholds": {"study": 33.33}})
        self.assertEqual(ids(r), ["LEVEL_LOW"])
        self.assertIn("No single dimension", r[0]["reason"])

    def test_multi_concern_escalates_priority(self):
        s = scored(55, 55, 27)             # study 90 -> 62.0 Medium, two concerns
        self.assertEqual(s["level"], "Medium")
        r = rules.evaluate(s)
        self.assertEqual(sorted(ids(r)), ["ACA_LOW", "ATT_LOW", "MULTI"])
        self.assertTrue(all(x["priority"] == 1 for x in r))

    def test_high_with_one_concern_gets_no_positive(self):
        s = scored(95, 95, 15)             # study 50 -> 86 High
        r = rules.evaluate(s)
        self.assertEqual(ids(r), ["STUDY_LOW"])
        self.assertEqual(r[0]["priority"], 3)

    def test_positive_feedback_switch(self):
        s = scored(90, 85, 27)             # 88 High, no concern
        self.assertEqual(ids(rules.evaluate(s)), ["POSITIVE"])
        self.assertEqual(rules.evaluate(s)[0]["priority"], 4)
        self.assertEqual(rules.evaluate(s, {"positive_feedback": False}), [])

    def test_watch_rule(self):
        s = scored(64, 64, 18)             # study 60 (not a concern) -> 63.2 Medium
        self.assertEqual(ids(rules.evaluate(s)), ["WATCH"])
        self.assertEqual(rules.evaluate(s, {"watch_margin": None}), [])
        self.assertEqual(rules.evaluate(s, {"watch_margin": 3.0}), [])

    def test_component_detail(self):
        comps = {"Midterm_Score": 80, "Final_Score": 41.5, "Assignments_Avg": 70, "Quizzes_Avg": 65, "Participation_Score": 50, "Projects_Score": 60}
        r = rules.evaluate(scored(70, 55, 24, comps=comps))
        aca = [x for x in r if x["rule_id"] == "ACA_LOW"][0]
        self.assertIn("final exam (41.50)", aca["reason"])
        r2 = rules.evaluate(scored(70, 55, 24, comps=comps), {"include_component_detail": False})
        self.assertNotIn("final exam", [x for x in r2 if x["rule_id"] == "ACA_LOW"][0]["reason"])

    def test_restricted_reasons_and_role_views(self):
        s = scored(52, 58, 9)              # 50.0 Low, three concerns
        r = rules.evaluate(s)
        self.assertEqual(sorted(ids(r)), ["ACA_LOW", "ATT_LOW", "LEVEL_LOW", "MULTI", "STUDY_LOW"])
        for x in r:
            self.assertNotIn("52.00", x["reason_restricted"])
        adv = rules.for_role(r, "academic_advisor")
        self.assertNotIn("ATT_LOW", ids(adv))
        for x in adv:
            self.assertNotIn("52.00", x["reason"])
            self.assertNotIn("attendance", x["evidence"])
            self.assertNotIn("attendance", x["reason"].lower())
        ins = rules.for_role(r, "instructor")
        self.assertNotIn("STUDY_LOW", ids(ins))
        self.assertIn("ATT_LOW", ids(ins))
        self.assertEqual(len(rules.for_role(r, "administrator")), 5)

    def test_sorted_by_priority(self):
        r = rules.evaluate(scored(52, 58, 9))
        self.assertEqual([x["priority"] for x in r], sorted(x["priority"] for x in r))


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.tr = tracking.Tracker(follow_up_days=14)
        self.bad = rules.evaluate(scored(52, 58, 9))      # 5 recommendations
        self.good = rules.evaluate(scored(90, 85, 27))    # POSITIVE only

    def test_sync_creates_then_is_idempotent(self):
        out = self.tr.sync("T1", self.bad, T0)
        self.assertEqual(len(out["created"]), 5)
        out2 = self.tr.sync("T1", self.bad, T0 + DAY)
        self.assertEqual(out2["created"], [])
        self.assertEqual(len(out2["confirmed"]), 5)
        self.assertEqual(len(self.tr.records), 5)
        self.assertTrue(all(r["last_confirmed_at"] == T0 + DAY for r in self.tr.records.values()))

    def test_cleared_when_condition_gone_and_reopen_links(self):
        self.tr.sync("T1", self.bad, T0)
        out = self.tr.sync("T1", self.good, T0 + 7 * DAY)
        self.assertEqual(len(out["cleared"]), 5)
        self.assertEqual(len(out["created"]), 1)
        cleared = [r for r in self.tr.records.values() if r["status"] == "cleared"]
        self.assertEqual(len(cleared), 5)
        self.assertTrue(all(r["closed_at"] == T0 + 7 * DAY for r in cleared))
        out3 = self.tr.sync("T1", self.bad, T0 + 30 * DAY)
        new_att = [self.tr.records[i] for i in out3["created"] if self.tr.records[i]["rule_id"] == "ATT_LOW"][0]
        old_att = [r for r in cleared if r["rule_id"] == "ATT_LOW"][0]
        self.assertEqual(new_att["supersedes"], old_att["id"])

    def test_transitions(self):
        rid = self.tr.sync("T1", self.bad, T0)["created"][0]
        self.tr.transition(rid, "acknowledged", "instructor1", T0 + DAY)
        self.tr.transition(rid, "in_progress", "instructor1", T0 + 2 * DAY, "met the student")
        self.tr.transition(rid, "resolved", "instructor1", T0 + 10 * DAY, "attendance improved")
        r = self.tr.records[rid]
        self.assertEqual(r["status"], "resolved")
        self.assertEqual([h["status"] for h in r["history"]], ["open", "acknowledged", "in_progress", "resolved"])
        with self.assertRaises(ValueError):
            self.tr.transition(rid, "open", "x", T0 + 11 * DAY)
        rid2 = self.tr.sync("T1", self.bad, T0)["confirmed"][0]
        with self.assertRaises(ValueError):
            self.tr.transition(rid2, "dismissed", "x", T0)
        with self.assertRaises(ValueError):
            self.tr.transition(rid2, "cleared", "x", T0)
        self.tr.transition(rid2, "dismissed", "advisor1", T0, "duplicate of an existing plan")
        self.assertEqual(self.tr.records[rid2]["status"], "dismissed")

    def test_overdue_and_assign(self):
        created = self.tr.sync("T1", self.bad, T0)["created"]
        self.assertEqual(self.tr.overdue(T0 + 13 * DAY), [])
        self.assertEqual(len(self.tr.overdue(T0 + 15 * DAY)), 5)
        self.tr.transition(created[0], "resolved", "a", T0 + DAY, "done")
        self.assertEqual(len(self.tr.overdue(T0 + 15 * DAY)), 4)
        self.tr.assign(created[1], "advisor1", "admin", T0)
        self.assertEqual(self.tr.records[created[1]]["assigned_to"], "advisor1")
        with self.assertRaises(ValueError):
            self.tr.assign(created[0], "advisor1", "admin", T0)

    def test_sync_rejects_other_students_recommendations(self):
        with self.assertRaises(ValueError):
            self.tr.sync("T2", self.bad, T0)


DS = os.environ.get("MODRIK_DATASET", dataset.DEFAULT_PATH)


@unittest.skipUnless(os.path.exists(DS), "primary dataset not available")
class DatasetIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.students = dataset.load_students(DS)
        cls.scored = [scoring.score_student(s) for s in cls.students]
        cls.recs = [rules.evaluate(s) for s in cls.scored]

    def test_level_counts_match_phase2(self):
        c = {lv: sum(1 for s in self.scored if s["level"] == lv) for lv in scoring.LEVELS}
        self.assertEqual(c, {"Low": 502, "Medium": 3858, "High": 640})

    def test_every_low_student_has_level_low_and_only_them(self):
        for s, r in zip(self.scored, self.recs):
            self.assertEqual(s["level"] == "Low", "LEVEL_LOW" in ids(r), s["student_id"])

    def test_low_students_have_a_dimension_concern_under_uniform_60(self):
        for s, r in zip(self.scored, self.recs):
            if s["level"] == "Low":
                self.assertTrue(set(ids(r)) & {"ATT_LOW", "ACA_LOW", "STUDY_LOW"}, s["student_id"])

    def test_no_duplicate_rules_and_multi_consistency(self):
        for r in self.recs:
            self.assertEqual(len(ids(r)), len(set(ids(r))))
            n = len(set(ids(r)) & {"ATT_LOW", "ACA_LOW", "STUDY_LOW"})
            self.assertEqual("MULTI" in ids(r), n >= 2)

    def test_attendance_rule_count_matches_direct_count(self):
        direct = sum(1 for s in self.scored if s["attendance"] < 60.0)
        self.assertEqual(sum(1 for r in self.recs if "ATT_LOW" in ids(r)), direct)

    def test_high_students_never_have_two_concerns(self):
        for s, r in zip(self.scored, self.recs):
            if s["level"] == "High":
                self.assertLess(len(set(ids(r)) & {"ATT_LOW", "ACA_LOW", "STUDY_LOW"}), 2)

    def test_recommendation_records_are_well_formed(self):
        for r in self.recs:
            for x in r:
                self.assertTrue(x["reason"] and x["action"] and x["target_roles"])
                self.assertIn(x["priority"], (1, 2, 3, 4))

    def test_tracker_sync_over_whole_dataset_is_idempotent(self):
        tr = tracking.Tracker()
        n1 = sum(len(tr.sync(s["student_id"], r, T0)["created"]) for s, r in zip(self.scored, self.recs))
        n2 = sum(len(tr.sync(s["student_id"], r, T0 + DAY)["created"]) for s, r in zip(self.scored, self.recs))
        self.assertEqual(n1, sum(len(r) for r in self.recs))
        self.assertEqual(n2, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
