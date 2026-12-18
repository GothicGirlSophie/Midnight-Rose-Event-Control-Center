import os
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from core.event_core import atomic_json, START, empty_state
from core.preview_core import DIRECTORIES, STATE_FILE, payload, publish_widget_state

class WidgetStabilityTests(TestCase):
    def test_transient_lock_keeps_original_and_retries(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "state.json"
            dest.write_text('{"value":1}', encoding="utf-8")
            real_replace = os.replace
            attempts = []
            def flaky(src, target):
                attempts.append(1)
                self.assertEqual(json.loads(dest.read_text())["value"], 1)
                if len(attempts) < 3:
                    raise PermissionError("simulated Windows sharing violation")
                real_replace(src, target)
            with patch("core.event_core.os.replace", side_effect=flaky), patch("core.event_core.sleep"):
                atomic_json(dest, {"value": 2})
            self.assertEqual(len(attempts), 3)
            self.assertEqual(json.loads(dest.read_text())["value"], 2)
            self.assertEqual(list(Path(folder).iterdir()), [dest])

    def test_permanent_lock_preserves_previous_json(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "state.json"
            dest.write_text('{"value":1}', encoding="utf-8")
            with patch("core.event_core.os.replace", side_effect=PermissionError("locked")) as replace, patch("core.event_core.sleep"):
                with self.assertRaises(PermissionError):
                    atomic_json(dest, {"value": 2})
                self.assertEqual(replace.call_count, 6)
            self.assertEqual(json.loads(dest.read_text())["value"], 1)
            self.assertEqual(list(Path(folder).iterdir()), [dest])

    def test_other_errors_not_retried(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder) / "state.json"
            with patch("core.event_core.os.replace", side_effect=OSError("disk full")) as replace:
                with self.assertRaises(OSError):
                    atomic_json(dest, {})
                self.assertEqual(replace.call_count, 1)
            self.assertFalse(dest.exists())

    def test_one_failed_folder_does_not_skip_other_folders(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for directory in DIRECTORIES:
                (root / directory).mkdir(parents=True)
            data = payload(empty_state(), True, 75600, START)
            def writer(path, data):
                if path.parent == root / DIRECTORIES[0]:
                    raise PermissionError("locked")
                atomic_json(path, data)
            errors = publish_widget_state(root, data, writer)
            self.assertEqual(len(errors), 1)
            self.assertEqual(errors[0][0], DIRECTORIES[0])
            for directory in DIRECTORIES[1:]:
                self.assertEqual(json.loads((root / directory / STATE_FILE).read_text()), data)
            self.assertFalse(publish_widget_state(root, data))
            self.assertTrue((root / DIRECTORIES[0] / STATE_FILE).exists())

    def test_http_json_snapshot_does_not_hold_file_open(self):
        from services.static_server import handler_for
        from io import BytesIO
        with TemporaryDirectory() as folder:
            root = Path(folder)
            state = root / "state.json"
            state.write_bytes(b'{"value":1}')
            handler = object.__new__(handler_for(root, ["/Widgets"]))
            handler.path = "/Widgets/state.json"
            headers = {}
            def responding(code):
                self.assertEqual(code, 200)
                # Change underlying file after the HTTP response starts.
                atomic_json(state, {"value": 2})
            handler.send_response = responding
            handler.send_header = lambda key, value: headers.update({key: value})
            handler.end_headers = lambda: None
            stream = handler.send_head()
            self.assertIsInstance(stream, BytesIO)
            with stream:
                self.assertEqual(stream.read(), b'{"value":1}')
            self.assertEqual(headers["Content-Length"], str(len(b'{"value":1}')))
            self.assertEqual(json.loads(state.read_text())["value"], 2)
