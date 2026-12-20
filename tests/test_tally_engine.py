import unittest
from tally_engine import compute_state, compute_all, heartbeat_status, PROGRAM, PREVIEW, NOT_LIVE, ATEM_OFFLINE


class TallyLogic(unittest.TestCase):
    def test_program_preview_not_live(self):
        self.assertEqual(compute_state(1, 1, 2, True), PROGRAM)     # OBS1 on Program
        self.assertEqual(compute_state(2, 1, 2, True), PREVIEW)     # OBS2 on Preview
        self.assertEqual(compute_state(3, 1, 2, True), NOT_LIVE)    # OBS3 on neither

    def test_program_wins_when_on_both_buses(self):
        self.assertEqual(compute_state(4, 4, 4, True), PROGRAM)

    def test_offline_or_unknown_is_never_not_live(self):
        self.assertEqual(compute_state(3, 1, 2, False), ATEM_OFFLINE)
        self.assertEqual(compute_state(3, None, None, True), ATEM_OFFLINE)

    def test_cut_then_preview_change_then_transition(self):
        obs = {f"OBS{i}": {"input": i} for i in range(1, 7)}
        s = compute_all(obs, 3, 2, True)                       # direct cut to 3
        self.assertEqual((s["OBS3"]["state"], s["OBS2"]["state"], s["OBS1"]["state"]), (PROGRAM, PREVIEW, NOT_LIVE))
        s = compute_all(obs, 3, 5, True)                       # preview changed
        self.assertEqual((s["OBS5"]["state"], s["OBS2"]["state"]), (PREVIEW, NOT_LIVE))
        s = compute_all(obs, 5, 3, True)                       # transition finished: buses swap
        self.assertEqual((s["OBS5"]["state"], s["OBS3"]["state"]), (PROGRAM, PREVIEW))

    def test_remapping(self):
        obs = {"OBS1": {"input": 11}}
        self.assertEqual(compute_all(obs, 11, 2, True)["OBS1"]["state"], PROGRAM)
        self.assertEqual(compute_all(obs, 1, 2, True)["OBS1"]["state"], NOT_LIVE)

    def test_heartbeat_status(self):
        self.assertEqual(heartbeat_status(0, 100, 2, False), "never")
        self.assertEqual(heartbeat_status(99, 100, 2, True), "online")
        self.assertEqual(heartbeat_status(90, 100, 2, True), "late")
        self.assertEqual(heartbeat_status(90, 100, 2, False), "offline")


if __name__ == "__main__":
    unittest.main()
