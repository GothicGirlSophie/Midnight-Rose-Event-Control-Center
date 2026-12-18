"""Event orchestration. Only explicit start/resume authorizes OBS scene changes."""
from datetime import timedelta
from time import monotonic
from shutil import copy2
from uuid import uuid4
from core.preview_core import STATE_FILE, WIDGETS, DIRECTORIES, payload, clamp_preview, preview_index, publish_widget_state
from PySide6.QtCore import QObject, QTimer, Signal
from core.constants import DATA_DIR, EVENT_ROOT, BASE_DIR
from core.event_core import (START, END, PHASES, now, load_state, empty_state, atomic_json,
    resolve_scene, start_state, stop_state, phase_index, elapsed, replace_with_retry)
from services.obs_manager import EVENT_COLLECTION
from services.obs_protocol import result_data

class EventManager(QObject):
    changed = Signal(dict)
    notice = Signal(str)

    def __init__(self, obs, parent=None):
        super().__init__(parent)
        self.obs = obs
        self.path = DATA_DIR / "event_state.json"
        self.widget_dir = EVENT_ROOT / "Widgets" / "Timer"
        self.armed = False
        self.preview_active = False
        self.preview_scenes = False
        self.preview_position = 0
        self.preview_playing = False
        self.preview_anchor = 0.0
        self.preview_anchor_position = 0
        self.preview_applied = None
        self.preview_last = 0.0
        self.preview_fail_since = None
        self.obs.preview_mode = False
        self.generation = 0
        self.applied = None
        self.inflight = False
        self.error = ""
        self.widget_error = ""
        self.last_tick = now()
        self.last_monotonic = monotonic()
        try:
            self.state = load_state(self.path)
        except (OSError, ValueError, TypeError, KeyError) as e:
            self.state = empty_state()
            self.error = f"Eventdatei nicht lesbar: {e}. Nicht überschrieben."
        self.obs.snapshot_changed.connect(self.obs_changed)
        self.obs.status_changed.connect(self.obs_status)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(500)
        if not self.error:
            self.export_widget()
        self.publish_preview()
        self.tick()

    def save(self, data):
        if self.error:
            self.notice.emit(self.error)
            return False
        try:
            atomic_json(self.path, data)
        except OSError as e:
            self.notice.emit(f"Eventstatus konnte nicht gespeichert werden: {e}")
            return False
        self.state = data
        self.export_widget()
        self.publish_preview()
        return True

    def export_widget(self):
        if not (self.widget_dir / "controlcenter.html").is_file():
            return
        try:
            atomic_json(self.widget_dir / "controlcenter_state.json", {
                "status": self.state["status"], "start": START.isoformat(),
                "end": END.isoformat(), "stopped_at": self.state["stopped_at"],
                "phases": [{"minute": p.minute, "title": p.title} for p in PHASES],
            })
            self.widget_error = ""
        except OSError as e:
            self.widget_error = f"Timer-Widget: {e}"
            self.notice.emit(self.widget_error)

    def publish_preview(self):
        data = payload(self.state, self.preview_active, self.preview_position, now())
        errors = publish_widget_state(EVENT_ROOT, data)
        if not errors:
            self.preview_last = monotonic()
            if self.preview_fail_since is not None:
                self.notice.emit("Widget-Synchronisierung wiederhergestellt.")
            self.preview_fail_since = None
            return True
        if self.preview_fail_since is None:
            self.preview_fail_since = monotonic()
            for folder, error in errors:
                self.notice.emit(f"Widget-Synchronisierung ({folder}): {error}")
            if self.preview_active:
                self.notice.emit("Kurzer Dateizugriffsfehler. Wiederhole automatisch.")
        return False

    def install_widget(self):
        if self.error or self.preview_active or self.state["status"] == "running" or not self.offline():
            self.notice.emit("Installation nur außerhalb von Event und Testmodus.")
            return
        backup = EVENT_ROOT / "Backups" / ("Widget_Update_051_" + uuid4().hex[:8])
        targets = dict(WIDGETS)
        if (self.widget_dir / "controlcenter.html").is_file():
            targets["timer-copy.html"] = "Widgets/Timer/controlcenter.html"
        try:
            files = []
            for source, relative in targets.items():
                dest = EVENT_ROOT / relative
                if not dest.is_file():
                    raise OSError(f"Originaldatei fehlt: {relative}")
                src = BASE_DIR / "ui" / "event_widgets" / ("timer.html" if source == "timer-copy.html" else source)
                content = src.read_bytes()
                files.append((dest, relative, content))
            for dest, relative, content in files:
                saved = backup / relative
                saved.parent.mkdir(parents=True, exist_ok=True)
                copy2(dest, saved)
            for dest, relative, content in files:
                tmp = dest.with_name(dest.name + ".preview-update.tmp")
                try:
                    tmp.write_bytes(content)
                    replace_with_retry(tmp, dest)
                finally:
                    tmp.unlink(missing_ok=True)
            self.publish_preview()
            self.notice.emit(f"Widgets aktualisiert. Sicherung: {backup}. OBS-Browserquellen neu laden.")
        except OSError as e:
            self.notice.emit(f"Widget-Installation fehlgeschlagen: {e}. Backup: {backup}")

    def offline(self):
        return (self.obs.ready and self.obs.snapshot.get("collection") == EVENT_COLLECTION
                and self.obs.snapshot.get("stream", {}).get("outputActive") is False
                and self.obs.snapshot.get("record", {}).get("outputActive") is False)

    def widgets_ready(self):
        try:
            return all(STATE_FILE.encode("ascii") in (EVENT_ROOT / relative).read_bytes() for relative in WIDGETS.values())
        except OSError:
            return False

    def enable_preview(self):
        if not self.widgets_ready():
            self.notice.emit("Zuerst Widgets aktualisieren und die OBS-Browserquellen neu laden.")
            return
        if self.error or self.armed or self.inflight or self.state["status"] == "running" or not self.offline() or self.obs.pending is not None:
            self.notice.emit("Testmodus nur mit verbundenem OBS, gestopptem Stream und Aufnahme außerhalb des echten Events.")
            self.emit()
            return
        token = self.generation
        def checked(results):
            try:
                stream, record = map(result_data, results)
                if token != self.generation or not self.offline() or stream.get("outputActive") is not False or record.get("outputActive") is not False:
                    raise ValueError("OBS nicht offline")
                self.preview_active = True
                self.obs.preview_mode = True
                self.preview_applied = None
                self.preview_fail_since = None
                if not self.publish_preview():
                    self.disable_preview("Widget-Synchronisierung fehlgeschlagen.")
                else:
                    self.notice.emit("Globaler Testmodus aktiv. Keine Live-Statistiken werden verändert.")
            except (ValueError, KeyError, TypeError) as e:
                self.notice.emit(f"Testmodus nicht aktiviert: {e}")
            self.emit()
        if not self.obs.send([("GetStreamStatus", {}), ("GetRecordStatus", {})], checked):
            self.notice.emit("OBS beschäftigt. Erneut versuchen.")

    def disable_preview(self, reason="Globaler Testmodus beendet."):
        self.generation += 1
        self.preview_active = False
        self.preview_scenes = False
        self.preview_playing = False
        self.preview_applied = None
        self.obs.preview_mode = False
        self.preview_fail_since = None
        self.publish_preview()
        self.notice.emit(reason)
        self.emit()

    def set_preview(self, value):
        self.preview_position = clamp_preview(value)
        self.preview_anchor = monotonic()
        self.preview_anchor_position = self.preview_position
        if self.preview_active:
            self.preview_last = 0.0
            self.emit()

    def toggle_playback(self):
        if not self.preview_active:
            return
        self.preview_playing = not self.preview_playing
        self.preview_anchor = monotonic()
        self.preview_anchor_position = self.preview_position
        self.emit()

    def set_preview_scenes(self, enabled):
        self.generation += 1
        self.preview_scenes = bool(enabled and self.preview_active and self.offline())
        self.preview_applied = None
        self.emit()

    def scenes(self):
        if not self.obs.ready or self.obs.snapshot.get("collection") != EVENT_COLLECTION:
            return []
        return [s["sceneName"] for s in self.obs.snapshot.get("scenes", []) if "sceneName" in s]

    def scene(self, number):
        return resolve_scene(number, self.scenes(), self.state["mapping"])

    def all_mapped(self):
        return all(self.scene(p.number) for p in PHASES)

    def map_scene(self, number, name):
        if self.armed or self.inflight or self.preview_active:
            return
        mapping = dict(self.state["mapping"])
        if name:
            if name not in self.scenes():
                return
            mapping[number] = name
        else:
            mapping.pop(number, None)
        self.save({**self.state, "mapping": mapping})
        self.emit()

    def start(self):
        if self.preview_active:
            self.notice.emit("Zuerst Testmodus beenden.")
            return
        if not self.all_mapped():
            self.notice.emit("OBS verbinden, alle geplanten Szenen prüfen und zuordnen.")
            return
        try:
            data = start_state(self.state, now())
        except ValueError as e:
            self.notice.emit(str(e))
            return
        if self.save(data):
            self.arm()
            self.notice.emit("Event gestartet. Szenenautomatik aktiv.")
        self.emit()

    def arm(self):
        if self.preview_active or self.error or self.inflight or self.state["status"] != "running" or not START <= now() < END or not self.all_mapped():
            self.notice.emit("Automatik nicht verfügbar: Event, OBS und Szenen prüfen.")
            return
        self.generation += 1
        self.armed = True
        self.applied = None
        self.last_tick = now()
        self.last_monotonic = monotonic()
        self.tick()

    def hold(self, reason="Szenenautomatik pausiert. Laufzeit läuft weiter."):
        self.generation += 1
        self.armed = False
        self.notice.emit(reason)
        self.emit()

    def stop(self):
        self.hold("Szenenautomatik deaktiviert.")
        self.save(stop_state(self.state, now()))
        self.emit()

    def obs_status(self, status):
        if status != "Verbunden":
            self.inflight = False
            if self.preview_active:
                self.disable_preview("OBS-Verbindung verloren. Testmodus beendet.")
            if self.armed:
                self.hold("OBS-Verbindung verloren. Automatik bewusst erneut freigeben.")

    def obs_changed(self, snapshot):
        if not self.obs.ready:
            self.inflight = False
        if self.preview_active and not self.offline():
            self.disable_preview("OBS-Stream, Aufnahme oder Szenensammlung geändert. Testmodus beendet.")
        if self.armed and not self.all_mapped():
            self.hold("OBS-Szenensammlung oder Szenen geändert. Automatik pausiert.")
        self.emit()

    def switch(self, target, automatic=False, index=None, preview=False):
        if self.inflight or not target or target not in self.scenes():
            return False
        token = self.generation
        def valid():
            return token == self.generation and self.obs.ready and (not preview or (self.preview_active and self.preview_scenes and self.offline() and preview_index(self.preview_position) == index)) and (not automatic or (
                self.armed and self.state["status"] == "running" and phase_index(now()) == index))
        def fail(reason):
            self.inflight = False
            if preview:
                self.disable_preview(reason)
            else:
                self.hold(reason)
        def done(results):
            self.inflight = False
            try:
                result_data(results[0])
            except (ValueError, KeyError, IndexError, TypeError) as e:
                fail(f"Szenenwechsel abgelehnt: {e}")
                return
            if token == self.generation and automatic:
                self.applied = index
            if token == self.generation and preview:
                self.preview_applied = index
            self.notice.emit(f"OBS bestätigt: {target}")
            self.obs.refresh()
            self.emit()
        def checked(results):
            if not valid():
                self.inflight = False
                return
            try:
                collection, scenes = map(result_data, results[:2])
                if preview:
                    stream, record = map(result_data, results[2:])
                    if stream.get("outputActive") is not False or record.get("outputActive") is not False:
                        raise ValueError("OBS nicht offline")
                if collection["currentSceneCollectionName"] != EVENT_COLLECTION or target not in [s["sceneName"] for s in scenes["scenes"]]:
                    raise ValueError("Falsche Szenensammlung oder fehlende Szene")
                if scenes.get("currentProgramSceneName") == target:
                    self.inflight = False
                    if automatic:
                        self.applied = index
                    if preview:
                        self.preview_applied = index
                    self.emit()
                    return
            except (ValueError, KeyError, TypeError) as e:
                fail(str(e))
                return
            if not self.obs.send([("SetCurrentProgramScene", {"sceneName": target})], done):
                fail("OBS beschäftigt. Szenenwechsel nicht gesendet.")
        requests = [("GetSceneCollectionList", {}), ("GetSceneList", {})]
        if preview:
            requests += [("GetStreamStatus", {}), ("GetRecordStatus", {})]
        self.inflight = self.obs.send(requests, checked)
        return self.inflight

    def manual(self, number):
        if self.preview_active:
            self.notice.emit("Im Testmodus Szenen über den Simulationsregler wechseln.")
            return
        self.hold("Manuelle Szenensteuerung: Automatik pausiert.")
        if not self.switch(self.scene(number)):
            self.notice.emit("Szenenwechsel nicht ausgeführt. OBS/Zuordnung prüfen oder erneut versuchen.")

    def tick(self):
        at = now()
        gap = (at - self.last_tick).total_seconds()
        mono_gap = monotonic() - self.last_monotonic
        self.last_tick, self.last_monotonic = at, monotonic()
        if self.armed and (gap > 15 or gap < 0 or abs(gap-mono_gap) > 5):
            self.hold("Zeitlücke oder Systemzeit geändert. Automatik zur Sicherheit pausiert.")
        if self.preview_active:
            if self.preview_playing:
                self.preview_position = clamp_preview(self.preview_anchor_position + monotonic() - self.preview_anchor)
                if self.preview_position >= 86400:
                    self.preview_playing = False
            if not self.offline():
                self.disable_preview("OBS nicht mehr offline. Testmodus beendet.")
            elif monotonic() - self.preview_last >= 1:
                if not self.publish_preview() and self.preview_fail_since is not None:
                    if monotonic() - self.preview_fail_since >= 2.0:
                        self.disable_preview("Widget-Synchronisierung dauerhaft fehlgeschlagen. Testmodus beendet.")
            if self.preview_active and self.preview_scenes and not self.inflight and self.preview_fail_since is None:
                index = preview_index(self.preview_position)
                if index is not None and index != self.preview_applied:
                    target = self.scene(PHASES[index].number)
                    if target:
                        self.switch(target, index=index, preview=True)
                    else:
                        self.set_preview_scenes(False)
                        self.notice.emit("Test-Szene fehlt. Szenenzuordnung prüfen.")
        if self.state["status"] == "running":
            if at >= END:
                if self.armed:
                    self.hold("24 Stunden beendet. Stream bleibt manuell steuerbar.")
                self.save(stop_state(self.state, END))
            elif self.armed:
                index = phase_index(at)
                if index is None:
                    self.hold("Zeit außerhalb des Events.")
                elif not self.inflight and index != self.applied:
                    target = self.scene(PHASES[index].number)
                    if target:
                        self.switch(target, True, index)
                    else:
                        self.hold("Geplante Szene fehlt.")
        self.emit()

    def emit(self):
        at = now()
        value = elapsed(self.state, at)
        self.changed.emit({"status": self.state["status"], "elapsed": value,
                           "phase": phase_index(at) if self.state["status"] == "running" else None,
                           "armed": self.armed, "inflight": self.inflight,
                           "ready": self.all_mapped(), "error": self.error,
                           "widget_error": self.widget_error, "scenes": self.scenes(),
                           "preview_active": self.preview_active, "preview_scenes": self.preview_scenes, "offline": self.offline(),
                           "preview_position": self.preview_position, "preview_playing": self.preview_playing})
