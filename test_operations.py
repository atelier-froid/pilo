"""Replay invariants on the exported appointments."""

from datetime import datetime
from unittest import TestCase
from unittest.mock import patch

from evidence import read_csv
from operations import MIN, Row, handle, info, tick
from tracking import issue

MOREL = "PLAN-2026-0031"
CONFLICT = "PLAN-2026-0009"
P1 = {"PLAN-2026-0024", "PLAN-2026-0089"}
TRANSFER = "2026-12-04T10:00"
TECHS = [{"tech": t, "minutes": 14} for t in ("E101", "E104")]


class OperationsTest(TestCase):
    def setUp(self) -> None:
        jobs = read_csv("interventions/interventions_planifiees")
        self.s: Row = {
            "now": datetime(2026, 12, 1, 7, 30),
            "alerts": {},
            "outbox": {},
            "jobs": {j["planif_id"]: j for j in jobs},
            "links": {},
        }
        self.jobs: dict[str, Row] = self.s["jobs"]
        self.morel = self.jobs[MOREL]

    def act(
        self, action: str, job: str = MOREL, tech: str = "E099", **fields: str
    ) -> None:
        handle(self.s, dict(job=job, action=action, tech=tech, **fields))
        tick(self.s)

    def held(self) -> set[str]:
        return {key for key, job in self.jobs.items() if job.get("held")}

    def test_conflict(self) -> None:
        for _ in range(2):
            self.act("hold", CONFLICT, quantity="2", available=TRANSFER)
            self.assertEqual(self.held(), P1)
            self.assertEqual(self.jobs["PLAN-2026-0173"]["technicien"], "E054")
            self.assertEqual(
                info(self.s, self.jobs[CONFLICT])["status"], "À replanifier"
            )
            for key in (CONFLICT, "PLAN-2026-0040"):
                self.assertEqual(
                    info(self.s, self.jobs[key])["eta"], "En attente de pièce"
                )

    def test_delayed_protected_stop_cannot_be_bypassed(self) -> None:
        protected = "PLAN-2026-0173"
        self.jobs[protected]["delay"] = 15
        blocked = self.jobs[CONFLICT]
        blocked["picked"] = True
        self.assertEqual(info(self.s, blocked)["previous"], protected)
        with self.assertRaises(ValueError):
            self.act("depart", CONFLICT, "E054", location="manual")

    def test_one_unit_cannot_be_used_twice(self) -> None:
        self.act("hold", CONFLICT, quantity="1", available=TRANSFER)
        self.assertEqual(len(self.held()), 1)
        (key,) = self.held()
        self.assertIn(key, P1)
        self.assertIn("part:" + next(iter(P1 - {key})), self.s["alerts"])
        tech = self.jobs[key]["technicien"]
        with self.assertRaises(ValueError):
            self.act("pickup", key, tech)
        self.s["now"] = datetime.fromisoformat(TRANSFER)
        self.act("pickup", key, tech)
        self.assertTrue(info(self.s, self.jobs[key])["ready"])
        self.act("cancel", key)
        self.act("hold", CONFLICT, quantity="1", available=TRANSFER)
        self.assertFalse(self.held())

    def test_cancel_releases_uncollected_unit(self) -> None:
        self.act("hold", CONFLICT, quantity="1", available=TRANSFER)
        first = self.held()
        self.act("cancel", next(iter(first)))
        self.assertEqual(self.held(), P1 - first)

    def test_revised_receipt_replaces_the_prior_plan(self) -> None:
        self.act("hold", CONFLICT, quantity="2", available=TRANSFER)
        self.act("hold", CONFLICT, quantity="1", available="2026-12-04T11:00")
        self.assertEqual(len(self.held()), 1)
        key = next(iter(self.held()))
        self.s["now"] = datetime.fromisoformat(TRANSFER)
        with self.assertRaises(ValueError):
            self.act("pickup", key, self.jobs[key]["technicien"])
        self.act("hold", CONFLICT, quantity="2", available="2026-12-06T09:00")
        self.assertFalse(self.held())

    def test_late_transfer(self) -> None:
        self.act("hold", CONFLICT, quantity="2", available="2026-12-06T09:00")
        self.assertFalse(self.held())

    def test_morel_with_spec_sample_drive_time(self) -> None:
        self.morel["travel_minutes"] = 14
        self.s["now"] = datetime(2026, 12, 4, 15, 10)
        issue(self.s, self.morel, "tracking", "0612345678", "Rendez-vous confirmé")
        self.assertFalse(info(self.s, self.morel)["ready"])
        with self.assertRaises(ValueError):
            self.act("pickup", "PLAN-2026-0001", "E101")
        self.act("pickup")
        view = info(self.s, self.morel)
        self.assertEqual(view["previous"], "PLAN-2026-0048")
        self.assertEqual(view["eta"], "15 h 30 – 15 h 40")
        self.act("delay", minutes="15")
        self.assertEqual(info(self.s, self.morel)["eta"], "15 h 45 – 15 h 55")
        self.assertEqual(len(self.s["outbox"]), 2)
        self.assertNotIn(view["previous"], str(self.s["outbox"]))
        self.act("depart", location="manual")
        self.assertEqual(info(self.s, self.morel)["eta"], "15 h 45 – 15 h 55")
        self.assertFalse(info(self.s, self.morel)["marker"])
        self.act("arrive")
        self.assertEqual(self.morel["arrived"], self.s["now"])
        self.assertEqual(len(self.s["outbox"]), 3)

    def test_same_reference_does_not_mean_same_unit(self) -> None:
        waiting = "PLAN-2026-0001"
        self.act("hold", quantity="1", available="2026-12-04T13:15")
        self.assertEqual(self.held(), {waiting})
        self.act("pickup")
        self.assertTrue(self.jobs[waiting]["held"])
        with self.assertRaises(ValueError):
            self.act("depart", waiting, "E101", location="simulated")
        self.assertNotIn("fix", self.jobs[waiting])

    def test_nearby_and_arrival_only_update_tracking(self) -> None:
        self.s["now"] = datetime(2026, 12, 4, 15, 10)
        issue(self.s, self.morel, "tracking", "0612345678", "Rendez-vous confirmé")
        self.act("pickup")
        self.act("depart", location="manual")
        self.assertFalse(self.morel["nearby"])
        sent = dict(self.s["outbox"])
        self.assertEqual(list(sent), [MOREL + ":tracking", MOREL + ":depart"])
        self.s["now"] += 5 * MIN
        tick(self.s)
        tick(self.s)
        self.assertTrue(self.morel["nearby"])
        self.act("arrive")
        self.assertEqual(self.s["outbox"], sent)

    def test_reassignment_with_current_position(self) -> None:
        issue(self.s, self.morel, "tracking", "0612345678", "Rendez-vous confirmé")
        self.act("pickup")
        self.act("depart", location="simulated")
        with patch("dispatch.candidates", return_value=TECHS):
            self.act("offer", tech="E101")
            self.assertTrue(info(self.s, self.morel)["marker"])
            self.act("accept", tech="E101")
            self.assertEqual(list(self.s["outbox"]), [MOREL + ":tracking", MOREL + ":depart"])
            self.assertNotIn("fix", self.morel)
            self.assertFalse(info(self.s, self.morel)["marker"])
            self.assertFalse(info(self.s, self.morel)["ready"])
            with self.assertRaises(ValueError):
                self.act("arrive", tech="E099")

    def test_tracking_ends(self) -> None:
        for event in ("stop", "arrive", "cancel", "stale"):
            self.setUp()
            self.act("pickup")
            self.act("depart", location="simulated")
            self.assertTrue(info(self.s, self.morel)["marker"])
            if event == "stale":
                self.s["now"] += 2 * MIN
                tick(self.s)
            else:
                self.act(event)
            self.assertNotIn("fix", self.morel)
            self.assertFalse(info(self.s, self.morel)["marker"])
            self.assertFalse(self.s["outbox"])

    def test_expiry_and_reassignment(self) -> None:
        self.act("pickup")
        self.act("depart", location="simulated")
        self.s["links"][MOREL + ":tracking"] = {}
        with patch("dispatch.candidates", return_value=TECHS):
            self.act("offer", tech="E101")
            self.s["now"] += 30 * MIN
            tick(self.s)
            with self.assertRaises(ValueError):
                self.act("accept", tech="E101")
            self.assertEqual(self.morel["technicien"], "E099")
            self.assertNotIn("offer", self.morel)
            self.assertIn("offer:" + MOREL, self.s["alerts"])
            self.act("offer")
            self.act("accept", tech="E104")
            self.assertNotIn("fix", self.morel)
            self.assertIn(MOREL + ":tracking", self.s["links"])
            self.assertFalse(self.morel["picked"])
            with self.assertRaises(ValueError):
                self.act("pickup", tech="E099")

    def test_decline_and_latest_possible_departure(self) -> None:
        self.s["now"] = datetime(2026, 12, 4, 17, 10)
        with patch("dispatch.candidates", return_value=TECHS):
            self.act("offer", tech="E101")
            self.assertEqual(self.morel["offer"]["expires"], self.s["now"] + 6 * MIN)
            self.act("decline", tech="E101")
            self.assertEqual(self.morel["offer"]["techs"], ["E104"])
            self.act("decline", tech="E104")
            self.assertIsNone(self.morel.get("offer"))
            self.assertIn("offer:" + MOREL, self.s["alerts"])
