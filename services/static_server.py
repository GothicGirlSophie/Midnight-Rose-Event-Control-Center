"""Loopback-only file server for OBS widgets, without project-wide access."""
import argparse
from io import BytesIO
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote


def handler_for(root, aliases, require_alias=False):
    root = Path(root).resolve()

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

        def send_head(self):
            path = unquote(urlsplit(self.path).path)
            for alias in aliases:
                if path == alias or path.startswith(alias + "/"):
                    path = path[len(alias):] or "/"
                    break
            else:
                if require_alias:
                    self.send_error(404)
                    return None
            try:
                # Reject Windows separators, traversal and absolute path components.
                parts = path.split("/")
                if any(p in (".", "..") or "\\" in p or ":" in p or "\x00" in p for p in parts):
                    raise ValueError()
                file = root.joinpath(*(p for p in parts if p)).resolve()
                if not file.is_relative_to(root):
                    raise ValueError()
                if file.is_dir():
                    file = (file / "index.html").resolve()
                if not file.is_relative_to(root) or not file.is_file():
                    raise ValueError()
                # Do not keep a Windows file handle open while sending mutable
                # JSON to OBS. A short in-memory snapshot also keeps Content-Length
                # consistent when the publisher atomically replaces the file.
                if file.suffix.lower() == ".json":
                    snapshot = file.read_bytes()
                    stream = BytesIO(snapshot)
                    length = len(snapshot)
                else:
                    stream = file.open("rb")
                    try:
                        length = os.fstat(stream.fileno()).st_size
                    except OSError:
                        stream.close()
                        raise
            except (OSError, ValueError):
                self.send_error(404)
                return None
            try:
                self.send_response(200)
                self.send_header("Content-Type", self.guess_type(str(file)))
                self.send_header("Content-Length", str(length))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return stream
            except Exception:
                stream.close()
                raise

    return Handler


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("port", type=int)
    parser.add_argument("root", type=Path)
    parser.add_argument("--alias", required=True)
    parser.add_argument("--require-alias", action="store_true")
    args = parser.parse_args()
    if not args.root.is_dir():
        parser.error("Ordner nicht gefunden")
    with ThreadingHTTPServer(("127.0.0.1", args.port),
                             handler_for(args.root, [args.alias], args.require_alias)) as server:
        print(f"OBS Widget Server: http://127.0.0.1:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
