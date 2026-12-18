"""Twitch REST and local statistics helpers, independent of Qt."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import tempfile
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

OAUTH = "https://id.twitch.tv/oauth2/"
HELIX = "https://api.twitch.tv/helix/"
EVENTSUB = "wss://eventsub.wss.twitch.tv/ws"
EXPECTED_LOGIN = "gothicgirlsophie"
SCOPES = ["moderator:read:followers", "channel:manage:broadcast"]


class ApiError(Exception):
    def __init__(self, status, code=""):
        self.status = status
        self.code = code
        super().__init__(f"HTTP {status}")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request_json(url, method="GET", headers=None, form=None, body=None):
    data = None
    headers = dict(headers or {})
    if form is not None:
        data = urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with build_opener(NoRedirect()).open(req, timeout=8) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except HTTPError as err:
        try:
            code = json.loads(err.read()).get("message", "")
        except Exception:
            code = ""
        # Only known machine-readable device-flow codes may be propagated.
        if code not in ("authorization_pending", "slow_down", "access_denied", "expired_token", "invalid device code"):
            code = ""
        raise ApiError(err.code, code) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise ApiError("Netzwerk/Antwort") from None


def helix(client_id, token, endpoint, params=None, method="GET", body=None):
    query = "?" + urlencode(params, doseq=True) if params else ""
    return request_json(HELIX + endpoint + query, method,
                        {"Client-Id": client_id, "Authorization": "Bearer " + token},
                        body=body)


def validate_token(token):
    return request_json(OAUTH + "validate", headers={"Authorization": "OAuth " + token})


def valid_eventsub_url(url):
    try:
        p = urlsplit(url)
        return (p.scheme == "wss" and p.hostname == "eventsub.wss.twitch.tv" and
                p.port in (None, 443) and not p.username and not p.password)
    except ValueError:
        return False


def safe_activation_url(url):
    p = urlsplit(url)
    return p.scheme == "https" and p.hostname in ("www.twitch.tv", "twitch.tv", "id.twitch.tv") and not p.username and not p.password


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     suffix=".tmp", delete=False) as file:
        tmp = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        except Exception:
            file.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def parse_time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


class EventStats:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {}
        if self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
                if isinstance(raw, dict):
                    self.data = raw
            except (OSError, ValueError):
                pass

    @property
    def active(self):
        return bool(self.data.get("active"))

    def start(self, followers):
        if self.active:
            raise ValueError("Erfassung läuft bereits.")
        if self.data:
            # Keep completed tests/previous event sessions before starting fresh.
            archive = self.path.parent / "twitch_archives" / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json")
            atomic_json(archive, self.data)
        self.data = {"active": True, "started": utcnow(), "ended": None,
                     "initial_followers": followers, "latest_followers": followers,
                     "follow_events": [], "eventsub_gaps": 0}
        self.save()

    def stop(self):
        if self.active:
            self.data["active"] = False
            self.data["ended"] = utcnow()
            self.save()

    def gap(self):
        if self.active:
            self.data["eventsub_gaps"] += 1
            self.save()

    def observed(self, followers):
        if self.active and isinstance(followers, int) and self.data.get("latest_followers") != followers:
            self.data["latest_followers"] = followers
            self.save()

    def follow(self, event, message_id):
        # Deduplicate retries and redundant deliveries without storing display names.
        if not self.active:
            return False
        try:
            stamp = event["followed_at"]
            user_id = event["user_id"]
            if parse_time(stamp) < parse_time(self.data["started"]):
                return False
        except (ValueError, KeyError, TypeError):
            return False
        entries = self.data["follow_events"]
        if any(e["id"] == message_id or (e["user_id"], e["at"]) == (user_id, stamp) for e in entries):
            return False
        entries.append({"id": message_id, "user_id": user_id, "at": stamp})
        self.save()
        return True

    def summary(self):
        if not self.data:
            return {"active": False, "new_followers": None, "net_followers": None, "gaps": 0}
        initial = self.data.get("initial_followers")
        latest = self.data.get("latest_followers")
        return {"active": self.active, "started": self.data.get("started"),
                "ended": self.data.get("ended"),
                "new_followers": len(self.data.get("follow_events", [])),
                "net_followers": latest - initial if isinstance(latest, int) and isinstance(initial, int) else None,
                "gaps": self.data.get("eventsub_gaps", 0)}

    def save(self):
        atomic_json(self.path, self.data)


def sync_overlays(root, followers, subscribers, stats):
    """Update only confirmed fields; caller explicitly enables syncing."""
    root = Path(root)
    if not isinstance(followers, int):
        return
    goal_path = root / "Widgets" / "Goals" / "goals.json"
    stat_path = root / "FinalMidnightStats" / "stats.json"
    if not goal_path.is_file() or not stat_path.is_file():
        raise ValueError("Overlay-Datei fehlt")
    goals = json.loads(goal_path.read_text(encoding="utf-8-sig"))
    final = json.loads(stat_path.read_text(encoding="utf-8-sig"))
    if not isinstance(goals, dict) or not {"followers", "subscribers"} <= goals.keys():
        raise ValueError("Goals-Felder stimmen nicht überein")
    required = {"test", "followers", "subscribers", "new_followers", "new_subscribers"}
    if not isinstance(final, dict) or not required <= final.keys():
        raise ValueError("Stats-Felder stimmen nicht überein")
    new_goals = dict(goals, followers=followers)
    if isinstance(subscribers, int):
        new_goals["subscribers"] = subscribers
    new_final = dict(final, test=False, followers=followers, subscribers=subscribers,
                     new_followers=stats.get("new_followers"), new_subscribers=None)
    if goals != new_goals:
        atomic_json(goal_path, new_goals)
    if final != new_final:
        atomic_json(stat_path, new_final)
