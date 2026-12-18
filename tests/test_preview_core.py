import unittest
from core.event_core import START, END, empty_state, PHASES
from core.preview_core import payload, preview_index, demo_stats, clamp_preview

class PreviewTests(unittest.TestCase):
    def test_boundaries(self):
        for pos, scene in [(43190,"08"),(43200,"08"),(50400,"10"),(75600,"11")]:
            self.assertEqual(PHASES[preview_index(pos)].number,scene)
        self.assertIsNone(preview_index(86400))

    def test_payload_does_not_mutate_live_state(self):
        state=empty_state()
        result=payload(state,True,43200,START)
        self.assertTrue(result["preview"]["enabled"])
        self.assertEqual(result["event"]["status"],"idle")
        self.assertEqual(result["preview"]["time"],"2027-01-01T00:00:00+01:00")
        self.assertEqual(state,empty_state())
        self.assertFalse(payload(state,False,43200,START)["preview"]["enabled"])

    def test_demo_counts(self):
        self.assertEqual(demo_stats(0),dict(followers=179,subscribers=3,new_followers=0,new_subscribers=0))
        self.assertEqual(demo_stats(86400),dict(followers=225,subscribers=10,new_followers=46,new_subscribers=7))
        self.assertEqual(clamp_preview(-10),0)
        self.assertEqual(clamp_preview(999999),86400)
