import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from urllib.error import HTTPError

from services.static_server import handler_for


class StaticServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "widgets"
        self.root.mkdir()
        (self.root / "widget.html").write_text("works", encoding="utf-8")
        (Path(self.temp.name) / "secret.txt").write_text("private", encoding="utf-8")
        self.servers = []

    def tearDown(self):
        for server, thread in self.servers:
            server.shutdown()
            server.server_close()
            thread.join()
        self.temp.cleanup()

    def start(self, alias, require_alias=False):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(self.root, [alias], require_alias))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.servers.append((server, thread))
        return f"http://127.0.0.1:{server.server_port}"

    def assert_missing(self, url):
        with self.assertRaises(HTTPError) as err:
            urlopen(url)
        self.assertEqual(err.exception.code, 404)

    def test_widget_alias_and_query(self):
        base = self.start("/Widgets")
        for path in ("/widget.html", "/Widgets/widget.html?test=1"):
            with urlopen(base + path) as result:
                self.assertEqual(result.read(), b"works")
                self.assertEqual(result.headers["Cache-Control"], "no-store")

    def test_stats_restricted(self):
        base = self.start("/FinalMidnightStats", True)
        with urlopen(base + "/FinalMidnightStats/widget.html?id=clock") as result:
            self.assertEqual(result.read(), b"works")
        self.assert_missing(base + "/widget.html")
        self.assert_missing(base + "/FinalMidnightStats")

    def test_traversal(self):
        base = self.start("/Widgets")
        for path in ("/%2e%2e/secret.txt", "/Widgets/%2e%2e/secret.txt",
                     "/%5c..%5csecret.txt", "/missing", "/"):
            self.assert_missing(base + path)


if __name__ == "__main__":
    unittest.main()
