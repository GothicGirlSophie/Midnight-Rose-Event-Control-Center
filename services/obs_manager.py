"""Asynchronous local OBS WebSocket connection. Never changes OBS on connect."""
import json
from time import monotonic
from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtWebSockets import QWebSocket
from services.obs_protocol import identify, batch, result_data, meter_peaks, INPUT_EVENTS, VOLUME_METERS

SERVICE = "MidnightRoseEventControlCenter"
ACCOUNT = "OBS_127.0.0.1_4455"
EVENT_COLLECTION = "Midnight Rose | Silvester 2026"


class OBSManager(QObject):
    status_changed = Signal(str)
    snapshot_changed = Signal(dict)
    busy_changed = Signal(bool)
    notice = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.socket = None
        self.status = "Offline"
        self.ready = False
        self.password = ""
        self.remember = False
        self.auto = False
        self.retries = 0
        self.pending = None
        self.snapshot = {}
        self.levels = {}
        self.level_timestamp = 0.0
        self.audio_signature = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.timed_out)
        self.poll = QTimer(self)
        self.poll.setInterval(2000)
        self.poll.timeout.connect(self.refresh)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self.open_socket)

    def set_status(self, value):
        self.status = value
        self.status_changed.emit(value)

    def saved_password(self):
        try:
            import keyring
            return keyring.get_password(SERVICE, ACCOUNT)
        except Exception:
            self.notice.emit("Windows Keyring nicht verfügbar. Passwort manuell eingeben.")
            return None

    def forget_password(self):
        self.remember = False
        try:
            import keyring
            if keyring.get_password(SERVICE, ACCOUNT) is not None:
                keyring.delete_password(SERVICE, ACCOUNT)
            self.notice.emit("Gespeichertes OBS-Passwort entfernt.")
        except Exception:
            self.notice.emit("Passwort konnte nicht aus Keyring entfernt werden.")

    def connect_obs(self, password, remember=False, auto=True):
        self.disconnect_obs()
        self.password = password
        self.remember = remember
        self.auto = auto
        self.retries = 0
        self.open_socket()

    def open_socket(self):
        self.retry.stop()
        self.close_socket()
        self.set_status("Verbindet ...")
        socket = QWebSocket()
        socket.setParent(self)
        self.socket = socket
        socket.textMessageReceived.connect(lambda message, s=socket: self.message(s, message))
        socket.disconnected.connect(lambda s=socket: self.lost(s, "OBS-Verbindung getrennt."))
        socket.errorOccurred.connect(lambda error, s=socket: self.lost(s, "OBS nicht erreichbar oder Anmeldung fehlgeschlagen."))
        self.timeout.start(5000)
        socket.open(QUrl("ws://127.0.0.1:4455"))

    def close_socket(self):
        self.timeout.stop()
        self.poll.stop()
        old, self.socket = self.socket, None
        self.pending = None
        self.ready = False
        self.snapshot = {}
        self.levels = {}
        self.level_timestamp = 0.0
        self.audio_signature = None
        self.snapshot_changed.emit({})
        self.busy_changed.emit(False)
        if old is not None:
            old.abort()
            old.deleteLater()

    def disconnect_obs(self):
        self.auto = False
        self.retry.stop()
        self.close_socket()
        self.password = ""
        self.set_status("Offline")

    def lost(self, socket, reason):
        if socket is not self.socket:
            return
        self.close_socket()
        self.notice.emit(reason)
        if self.auto and self.retries < 3:
            self.retries += 1
            self.set_status(f"Reconnect {self.retries}/3")
            self.retry.start(5000)
        else:
            self.auto = False
            self.password = ""
            self.set_status("Offline")

    def timed_out(self):
        if self.socket:
            self.lost(self.socket, "Zeitlimit für OBS-Anfrage erreicht. Keine Aktion wird wiederholt.")

    def message(self, socket, raw):
        if socket is not self.socket:
            return
        try:
            msg = json.loads(raw)
            op = msg.get("op")
            if op == 0 and not self.ready:
                self.socket.sendTextMessage(json.dumps(identify(msg, self.password, INPUT_EVENTS | VOLUME_METERS)))
            elif op == 2 and not self.ready:
                self.timeout.stop()
                self.ready = True
                self.retries = 0
                self.set_status("Verbunden")
                if self.remember:
                    try:
                        import keyring
                        keyring.set_password(SERVICE, ACCOUNT, self.password)
                    except Exception:
                        self.notice.emit("Passwort konnte nicht sicher gespeichert werden.")
                self.poll.start()
                self.refresh()
            elif op == 5 and self.ready:
                self.handle_event(msg.get("d", {}))
            elif op == 9 and self.pending:
                data = msg["d"]
                request_id, callback = self.pending
                if data.get("requestId") != request_id:
                    return
                self.timeout.stop()
                self.pending = None
                try:
                    callback(data["results"])
                except (KeyError, ValueError, TypeError) as err:
                    if callback == self.on_snapshot:
                        self.snapshot = {}
                        self.snapshot_changed.emit({})
                    self.notice.emit(f"OBS-Anfrage abgelehnt: {err}")
                finally:
                    self.busy_changed.emit(self.pending is not None)
        except (ValueError, KeyError, TypeError):
            self.lost(socket, "Ungültige OBS-Protokollantwort.")

    def handle_event(self, message):
        event = message.get("eventType")
        data = message.get("eventData", {})
        if event == "InputVolumeMeters":
            self.levels = meter_peaks(data)
            self.level_timestamp = monotonic()
        elif event in ("InputVolumeChanged", "InputMuteStateChanged"):
            name = data.get("inputName")
            current = self.snapshot.get("audio", {}).get(name)
            if current is None:
                return
            # Copy rather than mutating data previously delivered to the UI.
            updated = dict(current)
            for field in ("inputVolumeMul", "inputVolumeDb", "inputMuted"):
                if field in data:
                    updated[field] = data[field]
            new_audio = dict(self.snapshot["audio"])
            new_audio[name] = updated
            self.snapshot = {**self.snapshot, "audio": new_audio}
            self.snapshot_changed.emit(dict(self.snapshot))

    def current_levels(self):
        if not self.ready or monotonic() - self.level_timestamp > 0.7:
            return {}
        return self.levels

    def send(self, requests, callback):
        if not self.ready or self.pending is not None or not self.socket:
            return False
        request_id = str(uuid4())
        self.pending = (request_id, callback)
        self.busy_changed.emit(True)
        self.timeout.start(7000)
        self.socket.sendTextMessage(json.dumps(batch(request_id, requests)))
        return True

    def refresh(self):
        requests = [(name, {}) for name in (
            "GetVersion", "GetSceneCollectionList", "GetSceneList",
            "GetStreamStatus", "GetRecordStatus", "GetInputList")]
        self.send(requests, self.on_snapshot)

    def on_snapshot(self, results):
        if len(results) != 6:
            raise ValueError("Unvollständige Statusantwort")
        version, collection, scenes, stream, record, inputs = map(result_data, results)
        old_audio = self.snapshot.get("audio", {})
        input_names = {item["inputName"] for item in inputs.get("inputs", [])}
        old_audio = {name: data for name, data in old_audio.items() if name in input_names}
        snapshot = {
            "version": version.get("obsVersion", "?"),
            "websocket": version.get("obsWebSocketVersion", "?"),
            "collection": collection["currentSceneCollectionName"],
            "scene": scenes.get("currentProgramSceneName") or "",
            "scenes": sorted(scenes.get("scenes", []), key=lambda s: s.get("sceneIndex", 0)),
            "stream": stream,
            "record": record,
            "inputs": inputs.get("inputs", []),
            "audio": old_audio,
        }
        if snapshot["collection"] != self.snapshot.get("collection"):
            snapshot["audio"] = {}
            self.levels = {}
            self.level_timestamp = 0.0
        self.snapshot = snapshot
        self.snapshot_changed.emit(dict(snapshot))
        signature = (snapshot["collection"], tuple(sorted(input_names)))
        if signature != self.audio_signature:
            self.scan_audio()

    def scan_audio(self):
        if not self.snapshot or not self.ready or self.pending is not None:
            return
        names = [item["inputName"] for item in self.snapshot["inputs"]]
        self.audio_signature = (self.snapshot["collection"], tuple(sorted(set(names))))
        if not names:
            self.snapshot = {**self.snapshot, "audio": {}}
            self.snapshot_changed.emit(dict(self.snapshot))
            self.notice.emit("Keine Eingänge gefunden.")
            return
        # Probe in chunks to avoid oversized batches, including multimedia and global inputs.
        self._scan_chunk(names, {}, self.snapshot["collection"])

    def _scan_chunk(self, names, found, collection):
        if self.snapshot.get("collection") != collection:
            return
        selected, rest = names[:20], names[20:]
        if not selected:
            self.snapshot = {**self.snapshot, "audio": found}
            self.snapshot_changed.emit(dict(self.snapshot))
            self.notice.emit(f"{len(found)} Audioquellen gefunden.")
            return
        req = []
        for name in selected:
            req.extend([("GetInputVolume", {"inputName": name}), ("GetInputMute", {"inputName": name})])
        def done(results):
            if len(results) != len(req):
                raise ValueError("Unvollständige Audioantwort")
            for i, name in enumerate(selected):
                try:
                    volume = result_data(results[2*i])
                    mute = result_data(results[2*i+1])
                    found[name] = {**volume, **mute}
                except ValueError:
                    pass  # Inputs without audio are expected to reject the request.
            self._scan_chunk(rest, found, collection)
        self.send(req, done)

    def read_audio(self, name):
        def done(results):
            value = {**result_data(results[0]), **result_data(results[1])}
            audio = dict(self.snapshot.get("audio", {}))
            audio[name] = value
            self.snapshot = {**self.snapshot, "audio": audio}
            self.snapshot_changed.emit(dict(self.snapshot))
        self.send([("GetInputVolume", {"inputName": name}), ("GetInputMute", {"inputName": name})], done)

    def action(self, request, data, collection):
        if request in {"StartStream", "StartRecord"} and getattr(self, "preview_mode", False):
            self.notice.emit("Zuerst den Globalen Testmodus beenden.")
            return
        # Validate the current collection immediately before writes.
        if collection != EVENT_COLLECTION:
            self.notice.emit("Aktion gesperrt: Silvester-Szenensammlung nicht aktiv.")
            return
        def verified(results):
            if request in {"StartStream", "StartRecord"} and getattr(self, "preview_mode", False):
                self.notice.emit("Start blockiert: Globaler Testmodus aktiv.")
                return
            actual = result_data(results[0])["currentSceneCollectionName"]
            if actual != collection:
                self.notice.emit("Aktion abgebrochen: Szenensammlung geändert.")
                self.refresh()
                return
            def completed(results):
                result_data(results[0])
                self.notice.emit(f"{request}: erfolgreich.")
                if request in ("SetInputVolume", "SetInputMute"):
                    self.read_audio(data["inputName"])
                else:
                    self.refresh()
            self.send([(request, data)], completed)
        if not self.send([("GetSceneCollectionList", {})], verified):
            self.notice.emit("OBS ist gerade beschäftigt oder getrennt. Bitte erneut versuchen.")
