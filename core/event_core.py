"""Fixed Silvester 2026 schedule and persistent, timezone-aware event clock."""
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass
import json
import os
from time import sleep
from pathlib import Path
from tempfile import NamedTemporaryFile

CET = timezone(timedelta(hours=1), "MEZ")
START = datetime(2026, 12, 31, 12, tzinfo=CET)
END = START + timedelta(hours=24)
DURATION = 86400

@dataclass(frozen=True)
class Phase:
    minute: int
    title: str
    number: str

PHASES = (
    Phase(0, "Starting Soon", "01"),
    Phase(10, "Just Chatting", "02"),
    Phase(60, "Gaming", "03"),
    Phase(240, "Collab", "04"),
    Phase(360, "Community Games", "05"),
    Phase(480, "Challenges & Überraschung", "06"),
    Phase(600, "Jahresrückblick", "07"),
    Phase(705, "Silvester Countdown", "08"),
    Phase(750, "Gaming / New Year", "03"),
    Phase(840, "Sleep Sanctuary", "10"),
    Phase(1260, "The Awakening", "11"),
    Phase(1290, "Community / Just Chatting", "02"),
    Phase(1425, "Ending", "12"),
)

def now():
    return datetime.now(timezone.utc)

def seconds(at):
    return max(0, min(DURATION, int((at - START).total_seconds())))

def phase_index(at):
    if not START <= at < END:
        return None
    return next(i for i in reversed(range(len(PHASES))) if seconds(at) >= PHASES[i].minute * 60)

def phase_time(phase):
    return (START + timedelta(minutes=phase.minute)).strftime("%H:%M")

def format_duration(value):
    h, rest = divmod(value, 3600)
    m, s = divmod(rest, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

def replace_with_retry(source, destination):
    """Retry short sharing violations without deleting the old valid file."""
    delays = (0.02, 0.04, 0.08, 0.12, 0.2)
    for attempt in range(len(delays) + 1):
        try:
            os.replace(source, destination)
            return
        except OSError as exc:
            retryable = isinstance(exc, PermissionError) or getattr(exc, "winerror", None) in (5, 32, 33)
            if not retryable or attempt == len(delays):
                raise
            sleep(delays[attempt])


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as f:
            name = f.name
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        replace_with_retry(name, path)
    finally:
        if name:
            try:
                Path(name).unlink(missing_ok=True)
            except OSError:
                # Preserve the original write error if antivirus locks the temporary file.
                pass

def parse_time(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("Zeitpunkt ohne Zeitzone")
    return dt

def empty_state():
    return {"status": "idle", "started_at": None, "stopped_at": None, "mapping": {}}

def load_state(path):
    if not Path(path).exists():
        return empty_state()
    obj = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict) or obj.get("status") not in {"idle", "running", "stopped", "completed"}:
        raise ValueError("Ungültiger Eventstatus")
    if not isinstance(obj.get("mapping"), dict) or not all(isinstance(k, str) and isinstance(v, str) for k,v in obj["mapping"].items()):
        raise ValueError("Ungültige Szenenzuordnung")
    if obj["status"] != "idle" and not START <= parse_time(obj["started_at"]) < END:
        raise ValueError("Ungültiger Start")
    if obj["status"] in {"stopped", "completed"} and not parse_time(obj["started_at"]) <= parse_time(obj["stopped_at"]) <= END:
        raise ValueError("Ungültiges Ende")
    return obj

def elapsed(state, at):
    if state["status"] == "idle":
        return 0
    if state["status"] in {"stopped", "completed"}:
        return seconds(parse_time(state["stopped_at"]))
    return seconds(at)

def start_state(state, at):
    if state["status"] != "idle" or not START <= at < END:
        raise ValueError("Start nur innerhalb des Event-Zeitraums und einmalig möglich.")
    return {**state, "status": "running", "started_at": at.isoformat(), "stopped_at": None}

def stop_state(state, at):
    if state["status"] != "running":
        return state
    at = max(parse_time(state["started_at"]), min(at, END))
    return {**state, "status": "completed" if at >= END else "stopped", "stopped_at": at.isoformat()}

def resolve_scene(number, names, mapping):
    if number in mapping:
        return mapping[number] if mapping[number] in names else None
    matches = [n for n in names if n.startswith(number) and len(n) > len(number) and not n[len(number)].isdigit()]
    return matches[0] if len(matches) == 1 else None
