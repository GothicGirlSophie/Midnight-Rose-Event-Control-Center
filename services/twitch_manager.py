"""One serial background worker for Twitch OAuth, Helix and EventSub."""
import json
from queue import Queue, Empty
from threading import Thread, Event
from time import monotonic

from PySide6.QtCore import QObject, Signal
from core.constants import EVENT_ROOT, DATA_DIR
from services.twitch_core import (
    OAUTH, EVENTSUB, EXPECTED_LOGIN, SCOPES, ApiError, request_json, helix,
    validate_token, safe_activation_url, valid_eventsub_url, EventStats, sync_overlays
)

KEYRING_SERVICE = "MidnightRoseTwitch"


class TwitchManager(QObject):
    status_changed = Signal(str)
    snapshot_changed = Signal(dict)
    device_changed = Signal(dict)
    categories_changed = Signal(list)
    notice = Signal(str)
    eventsub_changed = Signal(str)
    stats_changed = Signal(dict)
    sync_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.commands = Queue()
        self.stopped = Event()
        self.worker = Thread(target=self.run, name="MidnightRoseTwitch", daemon=True)
        self.client_id = ""
        self.tokens = {}
        self.user_id = ""
        self.scopes = set()
        self.remember = False
        self.sync = False
        self.device = None
        self.device_due = 0
        self.next_poll = 0
        self.next_validate = 0
        self.next_ws = 0
        self.ws = None
        self.ws_deadline = 0
        self.ws_backoff = 5
        self.subscribed = False
        self.ws_blocked = False
        self.snapshot = {}
        self.stats = EventStats(DATA_DIR / "twitch_event_stats.json")
        self.worker.start()

    def submit(self, action, *args):
        if not self.stopped.is_set():
            self.commands.put((action, args))

    def shutdown(self):
        self.stopped.set()
        self.worker.join(timeout=0.3)

    def run(self):
        try:
            if self.stats.active:
                try:
                    self.stats.gap()
                except OSError:
                    self.notice.emit("Statistikdatei konnte nicht aktualisiert werden.")
            while not self.stopped.is_set():
                try:
                    action, args = self.commands.get(timeout=0.05)
                    self.handle(action, args)
                except Empty:
                    pass
                except ApiError as err:
                    self.notice.emit(f"Twitch-Anfrage fehlgeschlagen: {err}")
                    if not self.user_id and not self.device:
                        self.disconnect()
                except Exception:
                    self.notice.emit("Twitch-Aktion fehlgeschlagen. Einstellungen und Verbindung prüfen.")
                    if not self.user_id and not self.device:
                        self.disconnect()
                if self.stopped.is_set():
                    break
                now = monotonic()
                if self.device and now >= self.device_due:
                    self.poll_device()
                if self.user_id and now >= self.next_validate:
                    try:
                        self.ensure_valid()
                        self.next_validate = now + 3600
                    except ApiError as err:
                        self.next_validate = now + 30
                        self.status_changed.emit(f"Validierung: {err}")
                        if err.status in (400, 401, 403):
                            self.disconnect()
                            self.notice.emit("Twitch-Anmeldung abgelaufen. Bitte erneut anmelden.")
                    except Exception:
                        self.next_validate = now + 30
                        self.status_changed.emit("Validierung fehlgeschlagen")
                if self.user_id and now >= self.next_poll:
                    self.next_poll = now + 30
                    try:
                        self.refresh_snapshot()
                    except ApiError as err:
                        self.status_changed.emit(f"API-Fehler ({err})")
                        if err.status in (400, 401, 403):
                            self.disconnect()
                            self.notice.emit("Twitch-Anmeldung oder Berechtigungen prüfen.")
                    except Exception:
                        self.notice.emit("Statistik konnte nicht aktualisiert werden.")
                if self.user_id:
                    try:
                        self.poll_ws()
                    except Exception:
                        self.close_ws()
                        self.next_ws = monotonic() + 30
                        self.eventsub_changed.emit("EventSub-Fehler")
        finally:
            self.close_ws()

    def handle(self, action, args):
        if action == "login":
            self.begin_login(*args)
        elif action == "restore":
            self.restore(*args)
        elif action == "logout":
            if not self.user_id and not self.device and args:
                self.client_id = args[0].strip()
            self.disconnect(forget=True)
        elif action == "refresh" and self.user_id:
            self.refresh_snapshot()
        elif action == "search" and self.user_id:
            query = args[0].strip()
            result = self.api("search/categories", {"query": query, "first": 20}) if query else {"data": []}
            self.categories_changed.emit(result.get("data", []))
        elif action == "update_channel" and self.user_id:
            self.update_channel(*args)
        elif action == "sync":
            self.sync = bool(args[0]) and bool(self.user_id)
            self.sync_changed.emit(self.sync)
            self.publish()
        elif action == "stats_start":
            if self.user_id and isinstance(self.snapshot.get("followers"), int):
                self.stats.start(self.snapshot["followers"])
                if not self.subscribed:
                    self.stats.gap()
                self.publish()
            else:
                self.notice.emit("Bitte zuerst Twitch verbinden und Followerzahl abrufen.")
        elif action == "stats_stop":
            self.stats.stop()
            self.publish()
        elif action == "stats_read":
            self.stats_changed.emit(self.stats.summary())

    def begin_login(self, client_id, remember, include_subs):
        self.disconnect()
        self.client_id = client_id.strip()
        self.remember = remember
        scopes = SCOPES + (["channel:read:subscriptions"] if include_subs else [])
        self.status_changed.emit("Anmeldung läuft")
        result = request_json(OAUTH + "device", "POST",
                              form={"client_id": self.client_id, "scopes": " ".join(scopes)})
        if not safe_activation_url(result["verification_uri"]):
            raise ValueError("Ungültige Aktivierungsadresse")
        self.device = {"code": result["device_code"], "scope": " ".join(scopes),
                       "interval": max(5, int(result["interval"])),
                       "expires": monotonic() + int(result["expires_in"])}
        self.device_due = monotonic() + self.device["interval"]
        self.device_changed.emit({"url": result["verification_uri"], "code": result["user_code"]})

    def poll_device(self):
        device = self.device
        if not device:
            return
        if monotonic() >= device["expires"]:
            self.disconnect()
            self.notice.emit("Anmeldecode abgelaufen.")
            return
        self.device_due = monotonic() + device["interval"]
        try:
            tokens = request_json(OAUTH + "token", "POST", form={
                "client_id": self.client_id, "scopes": device["scope"],
                "device_code": device["code"], "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            self.device = None
            self.device_changed.emit({})
            self.accept_tokens(tokens)
        except ApiError as err:
            if err.code == "authorization_pending":
                return
            if err.code == "slow_down":
                device["interval"] += 5
                self.device_due = monotonic() + device["interval"]
                return
            if err.status == "Netzwerk/Antwort" or (isinstance(err.status, int) and err.status >= 500):
                return
            self.disconnect()
            self.notice.emit("Twitch-Anmeldung nicht abgeschlossen. Bitte neu starten.")
        except Exception:
            self.disconnect()
            self.notice.emit("Anmeldung konnte nicht bestätigt werden.")

    def restore(self, client_id):
        self.disconnect()
        self.client_id = client_id.strip()
        self.remember = True
        self.status_changed.emit("Gespeicherte Anmeldung laden")
        try:
            import keyring
            raw = keyring.get_password(KEYRING_SERVICE, self.client_id)
            if not raw:
                raise ValueError()
            self.tokens = json.loads(raw)
            try:
                self.accept_tokens(self.tokens)
            except ApiError as err:
                if err.status != 401:
                    raise
                self.rotate_token()
                self.accept_tokens(self.tokens)
        except Exception:
            self.disconnect()
            self.notice.emit("Keine gültige gespeicherte Anmeldung. Bitte neu anmelden.")

    def persist(self):
        if self.remember:
            try:
                import keyring
                keyring.set_password(KEYRING_SERVICE, self.client_id, json.dumps(self.tokens))
            except Exception:
                self.notice.emit("Token konnten nicht sicher gespeichert werden. Sitzung bleibt im RAM.")

    def accept_tokens(self, tokens):
        validation = validate_token(tokens["access_token"])
        if validation.get("client_id") != self.client_id or validation.get("login", "").lower() != EXPECTED_LOGIN:
            self.disconnect()
            self.notice.emit("Falscher Twitch-Kanal oder Client-ID. Bitte GothicGirlSophie anmelden.")
            return
        self.tokens = tokens
        self.scopes = set(validation.get("scopes", []))
        if not set(SCOPES).issubset(self.scopes):
            self.disconnect()
            self.notice.emit("Erforderliche OAuth-Berechtigungen fehlen.")
            return
        self.user_id = validation["user_id"]
        self.persist()
        self.status_changed.emit("Verbunden")
        self.next_validate = monotonic() + 3600
        self.next_poll = 0
        self.next_ws = 0
        self.ws_backoff = 5

    def rotate_token(self):
        token = self.tokens.get("refresh_token")
        if not token:
            raise ApiError(401)
        self.tokens = request_json(OAUTH + "token", "POST", form={
            "client_id": self.client_id, "grant_type": "refresh_token", "refresh_token": token})
        # Rotation invalidates the old refresh token: store the replacement immediately.
        self.persist()

    def ensure_valid(self):
        try:
            validation = validate_token(self.tokens["access_token"])
        except ApiError as err:
            if err.status != 401:
                raise
            self.rotate_token()
            validation = validate_token(self.tokens["access_token"])
        if (validation.get("client_id") != self.client_id or
                validation.get("user_id") != self.user_id or validation.get("login", "").lower() != EXPECTED_LOGIN):
            raise ApiError(401)
        self.scopes = set(validation.get("scopes", []))
        if not set(SCOPES).issubset(self.scopes):
            raise ApiError(403)

    def api(self, endpoint, params=None, method="GET", body=None):
        try:
            return helix(self.client_id, self.tokens["access_token"], endpoint, params, method, body)
        except ApiError as err:
            if err.status != 401:
                raise
            self.ensure_valid()
            # Retry reads only. Never automatically repeat a channel write.
            if method == "GET":
                return helix(self.client_id, self.tokens["access_token"], endpoint, params)
            raise ApiError(401)

    def refresh_snapshot(self):
        uid = self.user_id
        user = self.api("users", {"id": uid})["data"][0]
        if user.get("login", "").lower() != EXPECTED_LOGIN:
            self.disconnect()
            return
        channel = self.api("channels", {"broadcaster_id": uid})["data"][0]
        followers = self.api("channels/followers", {"broadcaster_id": uid, "first": 1})["total"]
        streams = self.api("streams", {"user_id": uid}).get("data", [])
        stream = streams[0] if streams else None
        kind = user.get("broadcaster_type", "")
        subscribers = None
        if kind in ("affiliate", "partner") and "channel:read:subscriptions" in self.scopes:
            try:
                subscribers = self.api("subscriptions", {"broadcaster_id": uid, "first": 1})["total"]
            except ApiError:
                pass
        self.snapshot = {"login": user["login"], "display_name": user["display_name"],
                         "broadcaster_type": kind, "followers": followers,
                         "subscribers": subscribers, "title": channel.get("title", ""),
                         "category": channel.get("game_name", ""), "category_id": channel.get("game_id", ""),
                         "live": bool(stream), "viewers": stream.get("viewer_count") if stream else 0,
                         "scope_subs": "channel:read:subscriptions" in self.scopes}
        self.status_changed.emit("Verbunden")
        self.stats.observed(followers)
        self.next_poll = monotonic() + 30
        self.publish()

    def publish(self):
        if self.stopped.is_set():
            return
        stats = self.stats.summary()
        self.stats_changed.emit(stats)
        self.snapshot_changed.emit(dict(self.snapshot))
        if self.sync and self.user_id and self.snapshot:
            try:
                sync_overlays(EVENT_ROOT, self.snapshot["followers"], self.snapshot["subscribers"], stats)
            except (OSError, ValueError, KeyError):
                self.sync = False
                self.sync_changed.emit(False)
                self.notice.emit("Overlay-Synchronisierung gestoppt: JSON-Struktur oder Dateizugriff prüfen.")

    def update_channel(self, title, category_id):
        body = {}
        if title is not None:
            if not title.strip() or len(title) > 140:
                self.notice.emit("Titel muss 1 bis 140 Zeichen enthalten.")
                return
            body["title"] = title.strip()
        if category_id:
            body["game_id"] = category_id
        if body:
            self.api("channels", {"broadcaster_id": self.user_id}, "PATCH", body)
            self.notice.emit("Twitch-Kanal aktualisiert.")
            self.refresh_snapshot()

    def close_ws(self):
        socket, self.ws = self.ws, None
        self.subscribed = False
        if socket:
            try:
                socket.close(timeout=0.2)
            except Exception:
                pass

    def disconnect(self, forget=False):
        if self.subscribed:
            self.stats.gap()
            self.stats_changed.emit(self.stats.summary())
        self.close_ws()
        if forget and self.client_id:
            try:
                import keyring
                if keyring.get_password(KEYRING_SERVICE, self.client_id):
                    keyring.delete_password(KEYRING_SERVICE, self.client_id)
            except Exception:
                self.notice.emit("Gespeicherte Anmeldung konnte nicht entfernt werden.")
        self.device = None
        self.tokens = {}
        self.user_id = ""
        self.scopes = set()
        self.snapshot = {}
        self.sync = False
        self.sync_changed.emit(False)
        self.ws_blocked = False
        self.status_changed.emit("Offline")
        self.eventsub_changed.emit("Offline")
        self.device_changed.emit({})
        self.snapshot_changed.emit({})

    def connect_ws(self, url=EVENTSUB, migrate=False):
        import websocket
        if not valid_eventsub_url(url):
            raise ValueError("EventSub-Adresse")
        new = websocket.create_connection(url, timeout=5)
        try:
            welcome = json.loads(new.recv())
            if welcome.get("metadata", {}).get("message_type") != "session_welcome":
                raise ValueError("EventSub welcome")
            session = welcome["payload"]["session"]
            if not migrate:
                self.api("eventsub/subscriptions", method="POST", body={
                    "type": "channel.follow", "version": "2",
                    "condition": {"broadcaster_user_id": self.user_id, "moderator_user_id": self.user_id},
                    "transport": {"method": "websocket", "session_id": session["id"]}})
            new.settimeout(0.1)
            old, self.ws = self.ws, new
            if old:
                try:
                    old.close(timeout=0.2)
                except Exception:
                    pass
            self.subscribed = True
            self.ws_backoff = 5
            self.keepalive = (session.get("keepalive_timeout_seconds") or 30) + 2
            self.ws_deadline = monotonic() + self.keepalive
            self.eventsub_changed.emit("Verbunden")
        except Exception:
            new.close(timeout=0.2)
            raise

    def ws_failed(self):
        if self.subscribed:
            self.stats.gap()
            self.stats_changed.emit(self.stats.summary())
        self.close_ws()
        self.eventsub_changed.emit("Reconnect / Polling")
        self.next_ws = monotonic() + self.ws_backoff
        self.ws_backoff = min(60, self.ws_backoff * 2)

    def poll_ws(self):
        if self.ws_blocked:
            return
        try:
            import websocket
        except ImportError:
            self.ws_blocked = True
            self.eventsub_changed.emit("websocket-client fehlt")
            return
        if not self.ws:
            if monotonic() < self.next_ws:
                return
            try:
                self.connect_ws()
            except Exception:
                self.ws_failed()
            return
        try:
            raw = self.ws.recv()
            if not raw:
                raise ValueError("EventSub geschlossen")
            message = json.loads(raw)
            metadata = message["metadata"]
            msg_type = metadata["message_type"]
            payload = message.get("payload", {})
            # Keepalive duration is negotiated on welcome; notification also proves liveness.
            self.ws_deadline = monotonic() + getattr(self, "keepalive", 32)
            if msg_type == "session_reconnect":
                url = payload["session"]["reconnect_url"]
                try:
                    self.connect_ws(url, migrate=True)
                except Exception:
                    self.ws_failed()
            elif msg_type == "notification" and metadata.get("subscription_type") == "channel.follow":
                event = payload["event"]
                if event.get("broadcaster_user_id") == self.user_id:
                    if self.stats.follow(event, metadata["message_id"]):
                        self.stats_changed.emit(self.stats.summary())
                    self.notice.emit("Follower-Event empfangen.")
                    self.next_poll = min(self.next_poll, monotonic() + 2)
            elif msg_type == "revocation":
                self.ws_failed()
                self.ws_blocked = True
                self.eventsub_changed.emit("Berechtigung widerrufen")
        except websocket.WebSocketTimeoutException:
            if monotonic() > self.ws_deadline:
                self.ws_failed()
        except Exception:
            self.ws_failed()
