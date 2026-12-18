"""Public widget payload; never includes Twitch credentials or modifies live statistics."""
from datetime import timedelta
from pathlib import Path
from core.event_core import START, END, DURATION, PHASES, phase_index, atomic_json

STATE_FILE = "midnight_rose_event_state.json"
WIDGETS = {
    "timer.html": "Widgets/Timer/index.html",
    "countdown.html": "Countdown/countdown.html",
    "fireworks.html": "Countdown/fireworks.html",
    "gaming.js": "Widgets/Goals/gaming.js",
    "goals.js": "Widgets/Goals/script.js",
    "stats.js": "FinalMidnightStats/widget.js",
}
DIRECTORIES = ("Widgets/Timer", "Widgets/Goals", "Countdown", "FinalMidnightStats")

def clamp_preview(value):
    return max(0, min(DURATION, int(value)))

def preview_index(value):
    return phase_index(START + timedelta(seconds=clamp_preview(value)))

def demo_stats(value):
    fraction = clamp_preview(value) / DURATION
    followers = 179 + int(46 * fraction)
    subscribers = 3 + int(7 * fraction)
    return {"followers": followers, "subscribers": subscribers,
            "new_followers": followers - 179, "new_subscribers": subscribers - 3}

def payload(state, enabled, position, at):
    position = clamp_preview(position)
    return {
        "version": 1, "generated_at": at.timestamp(),
        "event": {"status": state["status"], "start": START.isoformat(),
                  "end": END.isoformat(), "stopped_at": state["stopped_at"],
                  "phases": [{"minute": p.minute, "title": p.title} for p in PHASES]},
        "preview": {"enabled": bool(enabled), "elapsed": position,
                    "time": (START + timedelta(seconds=position)).isoformat(),
                    "stats": demo_stats(position)},
    }


def publish_widget_state(root, data, writer=atomic_json):
    """All destinations are independent: one failed write must not skip the others."""
    errors = []
    for folder in DIRECTORIES:
        directory = Path(root) / folder
        try:
            if directory.is_dir():
                writer(directory / STATE_FILE, data)
            elif data["preview"]["enabled"]:
                raise OSError("Widget-Ordner fehlt")
        except OSError as exc:
            errors.append((folder, exc))
    return errors
