import unittest
from datetime import timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from core.event_core import (START, END, DURATION, PHASES, phase_index, phase_time,
    elapsed, start_state, stop_state, empty_state, load_state, atomic_json,
    resolve_scene, format_duration)

class EventTests(unittest.TestCase):
    def at(self, minute):
        return START + timedelta(minutes=minute)

    def test_schedule(self):
        self.assertEqual((END-START).total_seconds(), 86400)
        self.assertEqual(START.astimezone(timezone.utc).hour, 11)
        for minute, number in [(0,"01"),(719,"08"),(720,"08"),(839,"03"),(840,"10"),(1259,"10"),(1260,"11"),(1439,"12")]:
            self.assertEqual(PHASES[phase_index(self.at(minute))].number, number)
        self.assertEqual(phase_time(PHASES[phase_index(self.at(840))]),"02:00")
        self.assertEqual(phase_time(PHASES[phase_index(self.at(1260))]),"09:00")
        self.assertIsNone(phase_index(END))
        self.assertIsNone(phase_index(START-timedelta(seconds=1)))

    def test_persistence(self):
        state = start_state(empty_state(), START+timedelta(minutes=5))
        with TemporaryDirectory() as d:
            path = Path(d)/"state.json"
            atomic_json(path,state)
            self.assertEqual(elapsed(load_state(path), self.at(840)), 50400)
            self.assertNotIn("armed",load_state(path))
            stopped = stop_state(state,self.at(900))
            atomic_json(path,stopped)
            self.assertEqual(elapsed(load_state(path), self.at(1000)),54000)

    def test_final(self):
        state = start_state(empty_state(),START)
        self.assertEqual(elapsed(state,END+timedelta(hours=1)),DURATION)
        final = stop_state(state,END+timedelta(hours=1))
        self.assertEqual(final["status"],"completed")
        self.assertEqual(format_duration(elapsed(final,END)),"24:00:00")

    def test_early_and_restart_guards(self):
        with self.assertRaises(ValueError):
            start_state(empty_state(),START-timedelta(seconds=1))
        with self.assertRaises(ValueError):
            start_state(start_state(empty_state(),START),self.at(1))
        with self.assertRaises(ValueError):
            start_state(empty_state(),END)

    def test_mapping(self):
        names = ["01 – Starting Soon","10 – Sleep Sanctuary","101 Other"]
        self.assertEqual(resolve_scene("10",names,{}),names[1])
        self.assertIsNone(resolve_scene("03",names,{}))
        self.assertIsNone(resolve_scene("10",names+["10 Other"],{}))
        self.assertIsNone(resolve_scene("10",names,{"10":"Missing"}))
        self.assertEqual(resolve_scene("10",names,{"10":names[1]}),names[1])

    def test_corruption(self):
        with TemporaryDirectory() as d:
            path=Path(d)/"state.json"
            path.write_text('{"status":"running"}')
            with self.assertRaises(ValueError):
                load_state(path)
