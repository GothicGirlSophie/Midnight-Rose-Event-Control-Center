"""Own only processes started by this application; never terminate external servers."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import socket
import sys
import time

from PySide6.QtCore import QObject, QProcess, QTimer, Signal
from core.constants import BASE_DIR, EVENT_ROOT, LOGS_DIR


@dataclass(frozen=True)
class ServerSpec:
    key: str
    name: str
    port: int
    directory: Path
    args: tuple[str, ...]
    page: str
    required: Path

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}{self.page}"


def build_specs():
    helper = BASE_DIR / "services" / "static_server.py"
    widgets = EVENT_ROOT / "Widgets"
    stats = EVENT_ROOT / "FinalMidnightStats"
    specs = [ServerSpec("widgets", "Widget Server", 8765, widgets,
                        ("-u", str(helper), "8765", str(widgets), "--alias", "/Widgets"),
                        "/SocialMedia/index.html", helper)]
    for key, name, port, folder, page in [
        ("arena", "Community Arena", 8766, "Arena", "/"),
        ("wheel", "Challenge Wheel", 8767, "ChallengeWheel", "/control.html"),
        ("chronicle", "Dark Chronicle", 8768, "DarkChronicle", "/control.html"),
        ("countdown", "Countdown", 8769, "Countdown", "/control.html"),
    ]:
        directory = EVENT_ROOT / folder
        # The Arena normally opens a browser. The Control Center has an explicit Open button.
        args = ("-u", "server.py")
        if key == "arena":
            args = ("-u", "-c", "import runpy, webbrowser; webbrowser.open=lambda *a, **k: False; runpy.run_path('server.py', run_name='__main__')")
        specs.append(ServerSpec(key, name, port, directory, args, page, directory / "server.py"))
    specs.append(ServerSpec("stats", "Final Midnight Stats", 8770, stats,
                            ("-u", str(helper), "8770", str(stats), "--alias",
                             "/FinalMidnightStats", "--require-alias"),
                            "/FinalMidnightStats/widget.html?id=clock", helper))
    return specs


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.035):
            return True
    except OSError:
        return False


class ServerManager(QObject):
    changed = Signal(str, str)
    logged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.specs = {s.key: s for s in build_specs()}
        self.processes = {}
        self.states = {}
        self.started_at = {}
        self.stopping = set()
        self.restarting = set()
        self.failed = set()
        self.closing = False
        self.log_dir = LOGS_DIR
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)

    def log(self, key, message):
        line = f"[{datetime.now():%H:%M:%S}] [{self.specs[key].name}] {message.rstrip()}"
        try:
            with (self.log_dir / "servers.log").open("a", encoding="utf-8") as file:
                file.write(line + "\n")
        except OSError as err:
            self.logged.emit(f"Logdatei nicht beschreibbar: {err}")
        self.logged.emit(line)

    def running(self, key):
        p = self.processes.get(key)
        return p is not None and p.state() != QProcess.ProcessState.NotRunning

    def state(self, key):
        spec = self.specs[key]
        if self.running(key):
            if key in self.stopping:
                return "Stoppt"
            if port_open(spec.port):
                return "Aktiv (eigener Prozess)"
            if time.monotonic() - self.started_at.get(key, 0) > 10:
                return "Port nicht erreichbar"
            return "Startet"
        if port_open(spec.port):
            return "Extern belegt"
        if key in self.failed:
            return "Fehler"
        if not spec.directory.is_dir() or not spec.required.is_file():
            return "Datei fehlt"
        return "Offline"

    def refresh(self):
        for key in self.specs:
            state = self.state(key)
            if self.states.get(key) != state:
                self.states[key] = state
                self.changed.emit(key, state)

    def start(self, key):
        if self.closing or self.running(key):
            return
        spec = self.specs[key]
        self.failed.discard(key)
        if port_open(spec.port):
            self.log(key, f"Port {spec.port} extern belegt – kein zweiter Prozess gestartet.")
            self.refresh()
            return
        if not spec.directory.is_dir() or not spec.required.is_file():
            self.log(key, f"Ordner oder Datei fehlt: {spec.directory} / {spec.required}")
            self.refresh()
            return
        previous = self.processes.get(key)
        if previous is not None:
            previous.deleteLater()
        p = QProcess(self)
        self.processes[key] = p
        p.setWorkingDirectory(str(spec.directory))
        p.setProgram(sys.executable)
        p.setArguments(list(spec.args))
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyReadStandardOutput.connect(lambda k=key, proc=p: self.read(k, proc))
        p.finished.connect(lambda code, status, k=key, proc=p: self.finished(k, proc, code))
        p.errorOccurred.connect(lambda error, k=key, proc=p: self.error(k, proc, error))
        self.started_at[key] = time.monotonic()
        self.log(key, f"Starte auf Port {spec.port} ...")
        p.start()
        self.refresh()

    def read(self, key, p):
        output = bytes(p.readAllStandardOutput()).decode("utf-8", errors="replace").strip()
        if output:
            self.log(key, output)

    def error(self, key, p, error):
        if self.processes.get(key) is not p:
            return
        self.log(key, p.errorString())
        if error == QProcess.ProcessError.FailedToStart:
            self.failed.add(key)
            self.stopping.discard(key)
            self.restarting.discard(key)
        self.refresh()

    def finished(self, key, p, code):
        if self.processes.get(key) is not p:
            return
        self.read(key, p)
        expected = key in self.stopping
        self.stopping.discard(key)
        if not expected:
            self.failed.add(key)
        self.log(key, f"Prozess beendet (Code {code}).")
        self.refresh()
        if key in self.restarting and not self.closing:
            QTimer.singleShot(200, lambda: self.restart_pending(key))

    def restart_pending(self, key):
        if key in self.restarting and not self.closing:
            self.restarting.discard(key)
            self.start(key)

    def stop(self, key):
        if not self.running(key):
            return
        p = self.processes[key]
        self.stopping.add(key)
        self.log(key, "Stoppe eigenen Prozess ...")
        p.terminate()
        QTimer.singleShot(1500, lambda: self.force_stop(key, p))
        self.refresh()

    def force_stop(self, key, p):
        if self.processes.get(key) is p and key in self.stopping and self.running(key):
            p.kill()

    def restart(self, key):
        if self.running(key):
            self.restarting.add(key)
            self.stop(key)
        else:
            self.start(key)

    def start_all(self):
        for key in self.specs:
            self.start(key)

    def stop_all(self):
        self.restarting.clear()
        for key in self.specs:
            self.stop(key)

    def shutdown(self):
        self.closing = True
        self.timer.stop()
        self.stop_all()
        # Terminate all in parallel, then use a shared deadline before forced stop.
        deadline = time.monotonic() + 2
        for key, p in self.processes.items():
            if self.running(key):
                p.waitForFinished(max(0, int((deadline - time.monotonic()) * 1000)))
        for key, p in self.processes.items():
            if self.running(key):
                p.kill()
        for key, p in self.processes.items():
            if self.running(key):
                p.waitForFinished(1000)
