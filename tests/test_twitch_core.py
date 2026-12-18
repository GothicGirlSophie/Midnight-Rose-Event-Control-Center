import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
from services.twitch_core import EventStats, sync_overlays, valid_eventsub_url, safe_activation_url


class TwitchCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_stats_session_dedup(self):
        file = self.root / "stats.json"
        stats = EventStats(file)
        self.assertIsNone(stats.summary()["new_followers"])
        stats.start(179)
        now = datetime.now(timezone.utc) + timedelta(seconds=1)
        event = {"user_id": "123", "followed_at": now.isoformat()}
        self.assertTrue(stats.follow(event, "event-1"))
        self.assertFalse(stats.follow(event, "event-1"))
        self.assertFalse(stats.follow(event, "event-2"))
        self.assertFalse(stats.follow({"user_id": "1", "followed_at": "2020-01-01T00:00:00Z"}, "old"))
        stats.observed(180)
        stats.gap()
        stats = EventStats(file)
        self.assertEqual(stats.summary()["new_followers"], 1)
        self.assertEqual(stats.summary()["net_followers"], 1)
        self.assertEqual(stats.summary()["gaps"], 1)
        stats.stop()
        self.assertFalse(stats.follow({"user_id": "5", "followed_at": now.isoformat()}, "new"))
        stats.start(180)
        self.assertEqual(stats.summary()["new_followers"], 0)
        self.assertEqual(len(list((self.root / "twitch_archives").glob("*.json"))), 1)

    def prepare(self):
        goal = self.root / "Widgets" / "Goals" / "goals.json"
        final = self.root / "FinalMidnightStats" / "stats.json"
        goal.parent.mkdir(parents=True)
        final.parent.mkdir()
        goal.write_text(json.dumps({"followers": 179, "subscribers": 3, "custom": 9}))
        final.write_text(json.dumps({"test": True, "followers": None, "subscribers": None,
                                    "new_followers": None, "new_subscribers": None, "custom": 2}))
        return goal, final

    def test_overlay_no_sub_data(self):
        goal, final = self.prepare()
        sync_overlays(self.root, 180, None, {"new_followers": 1})
        self.assertEqual(json.loads(goal.read_text()), {"followers": 180, "subscribers": 3, "custom": 9})
        self.assertEqual(json.loads(final.read_text()), {"test": False, "followers": 180, "subscribers": None,
                            "new_followers": 1, "new_subscribers": None, "custom": 2})

    def test_overlay_no_fake_values(self):
        goal, final = self.prepare()
        before = goal.read_bytes(), final.read_bytes()
        sync_overlays(self.root, None, None, {})
        self.assertEqual(before, (goal.read_bytes(), final.read_bytes()))

    def test_overlay_wrong_schema(self):
        goal, final = self.prepare()
        final.write_text("{}")
        before = goal.read_bytes()
        with self.assertRaises(ValueError):
            sync_overlays(self.root, 180, None, {})
        self.assertEqual(goal.read_bytes(), before)

    def test_overlay_real_subs(self):
        goal, final = self.prepare()
        sync_overlays(self.root, 180, 7, {"new_followers": 1})
        self.assertEqual(json.loads(goal.read_text())["subscribers"], 7)
        self.assertEqual(json.loads(final.read_text())["subscribers"], 7)

    def test_urls(self):
        self.assertTrue(valid_eventsub_url("wss://eventsub.wss.twitch.tv/ws?reconnect=1"))
        self.assertFalse(valid_eventsub_url("wss://eventsub.wss.twitch.tv.evil.test/ws"))
        self.assertFalse(valid_eventsub_url("ws://eventsub.wss.twitch.tv/ws"))
        self.assertTrue(safe_activation_url("https://www.twitch.tv/activate"))
        self.assertFalse(safe_activation_url("https://twitch.tv.evil.test/activate"))


if __name__ == "__main__":
    unittest.main()
