from PySide6.QtCore import Qt, QTimer, QSettings
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QLineEdit,
    QCheckBox, QComboBox, QSlider, QMessageBox, QPlainTextEdit, QProgressBar
)
from services.obs_manager import EVENT_COLLECTION
from services.obs_protocol import db_from_mul, meter_display
import math


class OBSPage(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.snapshot = {}
        self.busy = False
        self.settings = QSettings("GothicGirlSophie", "MidnightRoseControlCenter")
        self.quick = {}
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(25, 25, 25, 25)
        self.layout.setSpacing(9)
        heading = QLabel("OBS Studio")
        heading.setObjectName("Heading")
        self.layout.addWidget(heading)
        self.status = QLabel("Offline")
        self.status.setObjectName("Metric")
        self.layout.addWidget(self.status)
        card = self.card("VERBINDUNG · 127.0.0.1:4455")
        row = QHBoxLayout()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("OBS WebSocket Passwort")
        row.addWidget(self.password, 1)
        self.connect_button = self.button(row, "Verbinden", self.connect_obs)
        self.disconnect_button = self.button(row, "Trennen", manager.disconnect_obs)
        card.addLayout(row)
        row = QHBoxLayout()
        self.remember = QCheckBox("Passwort sicher speichern")
        self.auto = QCheckBox("Wiederverbinden")
        self.auto.setChecked(True)
        row.addWidget(self.remember)
        row.addWidget(self.auto)
        self.button(row, "Passwort vergessen", self.forget)
        card.addLayout(row)
        self.collection = QLabel("Szenensammlung: —")
        self.collection.setWordWrap(True)
        self.info = QLabel("OBS: —")
        card.addWidget(self.info)
        card.addWidget(self.collection)

        card = self.card("STREAM & AUFNAHME")
        row = QHBoxLayout()
        self.stream_label = QLabel("Stream: —")
        self.record_label = QLabel("Aufnahme: —")
        row.addWidget(self.stream_label, 1)
        row.addWidget(self.record_label, 1)
        card.addLayout(row)
        row = QHBoxLayout()
        self.stream_start = self.button(row, "Stream starten", lambda: self.output_action("StartStream", "Stream wirklich starten? Du gehst live."))
        self.stream_stop = self.button(row, "Stream stoppen", lambda: self.output_action("StopStream", "Livestream wirklich beenden?"))
        self.record_start = self.button(row, "Aufnahme starten", lambda: self.output_action("StartRecord", "Aufnahme wirklich starten?"))
        self.record_stop = self.button(row, "Aufnahme stoppen", lambda: self.output_action("StopRecord", "Aufnahme wirklich beenden?"))
        card.addLayout(row)

        card = self.card("PROGRAMM-SZENE")
        self.current_scene = QLabel("Aktuell: —")
        self.current_scene.setWordWrap(True)
        card.addWidget(self.current_scene)
        row = QHBoxLayout()
        self.scenes = QComboBox()
        row.addWidget(self.scenes, 1)
        self.switch = self.button(row, "Szene wechseln", self.change_scene)
        self.technical = self.button(row, "Technical Difficulties", self.technical_scene)
        card.addLayout(row)
        self.scenes.currentIndexChanged.connect(self.update_controls)

        card = self.card("AUDIO-MIXER · LIVE")
        row = QHBoxLayout()
        self.audio = QComboBox()
        row.addWidget(self.audio, 1)
        self.scan = self.button(row, "Neu suchen", manager.scan_audio)
        self.read = self.button(row, "Werte lesen", self.read_audio)
        card.addLayout(row)
        self.audio_state = QLabel("Audioquellen werden automatisch erkannt.")
        card.addWidget(self.audio_state)
        row = QHBoxLayout()
        self.meter, self.meter_label = self.create_meter(row)
        card.addLayout(row)
        row = QHBoxLayout()
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(-60, 0)
        self.volume.setValue(-15)
        self.volume_value = QLabel("−15 dB")
        self.volume.valueChanged.connect(lambda value: self.volume_value.setText(f"{value} dB"))
        row.addWidget(self.volume, 1)
        row.addWidget(self.volume_value)
        self.apply_volume = self.button(row, "Übernehmen", self.set_volume)
        self.mute = self.button(row, "Stumm", lambda: self.set_mute(True))
        self.unmute = self.button(row, "Ton an", lambda: self.set_mute(False))
        card.addLayout(row)
        self.audio.currentIndexChanged.connect(self.audio_selection)

        # Mapping is explicit, never automatically guesses which source is the microphone.
        label = QLabel("Schnellzugriff · Quelle einmal zuordnen")
        label.setObjectName("Subtitle")
        card.addWidget(label)
        for key, title in (("mic", "Mikrofon"), ("music", "Musik"), ("alerts", "Sound Alerts")):
            row = QHBoxLayout()
            role = QLabel(title)
            role.setFixedWidth(90)
            row.addWidget(role)
            combo = QComboBox()
            row.addWidget(combo, 2)
            meter, meter_label = self.create_meter(row)
            button = self.button(row, "Auswählen", lambda k=key: self.select_quick(k))
            self.quick[key] = (combo, meter, meter_label, button)
            combo.currentIndexChanged.connect(lambda index, k=key: self.save_quick(k))
            card.addLayout(row)

        card = self.card("BROWSERQUELLEN")
        row = QHBoxLayout()
        self.browsers = QComboBox()
        row.addWidget(self.browsers, 1)
        self.reload = self.button(row, "Cache aktualisieren", self.refresh_browser)
        card.addLayout(row)
        self.browsers.currentIndexChanged.connect(self.update_controls)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(150)
        self.log.setMinimumHeight(100)
        self.layout.addWidget(self.log)
        self.layout.addStretch()

        manager.status_changed.connect(self.show_status)
        manager.snapshot_changed.connect(self.show_snapshot)
        manager.busy_changed.connect(self.set_busy)
        manager.notice.connect(self.log.appendPlainText)
        self.update_controls()
        self.meter_timer = QTimer(self)
        self.meter_timer.setInterval(100)
        self.meter_timer.timeout.connect(self.update_meters)
        self.meter_timer.start()
        QTimer.singleShot(0, self.startup)

    def card(self, title):
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(15, 9, 15, 9)
        layout.setSpacing(6)
        label = QLabel(title)
        label.setObjectName("Subtitle")
        layout.addWidget(label)
        self.layout.addWidget(frame)
        return layout

    def button(self, row, name, callback):
        button = QPushButton(name)
        button.setObjectName("CompactButton")
        button.clicked.connect(lambda checked=False: callback())
        row.addWidget(button)
        return button

    def create_meter(self, row):
        meter = QProgressBar()
        meter.setObjectName("AudioMeter")
        meter.setRange(0, 100)
        meter.setTextVisible(False)
        meter.setValue(0)
        meter.setFixedHeight(12)
        row.addWidget(meter, 1)
        label = QLabel("—")
        label.setMinimumWidth(90)
        label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(label)
        return meter, label

    def update_meter(self, name, meter, label, levels):
        value, text = meter_display(levels.get(name))
        meter.setValue(value)
        label.setText(text)
        # Right-edge warning threshold is based on actual reported dBFS.
        color = "#ff557a" if value >= 100 else "#f0b765" if value >= 90 else "#79e1ad"
        if label.property("meterColor") != color:
            label.setProperty("meterColor", color)
            label.setStyleSheet(f"color: {color};")

    def update_meters(self):
        if not self.isVisible():
            return
        levels = self.manager.current_levels()
        self.update_meter(self.audio.currentText(), self.meter, self.meter_label, levels)
        for combo, meter, label, _ in self.quick.values():
            self.update_meter(combo.currentData(), meter, label, levels)

    def update_quick(self):
        active = self.snapshot.get("collection") == EVENT_COLLECTION
        names = sorted(self.snapshot.get("audio", {}), key=str.casefold) if active else []
        for key, (combo, _, _, button) in self.quick.items():
            wanted = self.settings.value(f"audio_roles/{key}", "", type=str)
            data = [combo.itemData(i) for i in range(combo.count())]
            if data != [""] + names:
                combo.blockSignals(True)
                combo.clear()
                combo.addItem("— Quelle zuordnen —", "")
                for name in names:
                    combo.addItem(name, name)
                idx = combo.findData(wanted)
                combo.setCurrentIndex(idx if idx >= 0 else 0)
                combo.blockSignals(False)
            combo.setEnabled(active and bool(names))
            button.setEnabled(active and bool(combo.currentData()))

    def save_quick(self, key):
        combo, _, _, button = self.quick[key]
        if self.snapshot.get("collection") != EVENT_COLLECTION:
            return
        self.settings.setValue(f"audio_roles/{key}", combo.currentData() or "")
        button.setEnabled(bool(combo.currentData()))

    def select_quick(self, key):
        combo = self.quick[key][0]
        name = combo.currentData()
        if name in self.snapshot.get("audio", {}):
            self.audio.setCurrentText(name)

    def startup(self):
        saved = self.manager.saved_password()
        if saved is not None:
            self.remember.setChecked(True)
            self.manager.connect_obs(saved, True, True)

    def connect_obs(self):
        password = self.password.text()
        if not password and self.remember.isChecked():
            password = self.manager.saved_password() or ""
        self.password.clear()
        self.manager.connect_obs(password, self.remember.isChecked(), self.auto.isChecked())

    def forget(self):
        self.remember.setChecked(False)
        self.manager.forget_password()

    def show_status(self, state):
        self.status.setText(state)
        self.status.setStyleSheet("color: #79e1ad;" if state == "Verbunden" else "color: #d998cb;")
        self.update_controls()

    def set_busy(self, busy):
        self.busy = busy
        self.update_controls()

    def fill(self, combo, values, preferred=None):
        values = list(values)
        previous = combo.currentText()
        if [combo.itemText(i) for i in range(combo.count())] == values:
            return
        combo.blockSignals(True)
        combo.clear()
        combo.addItems(values)
        target = previous if previous in values else preferred
        if target in values:
            combo.setCurrentText(target)
        combo.blockSignals(False)

    def show_snapshot(self, snapshot):
        previous_audio = self.snapshot.get("audio", {}).get(self.audio.currentText())
        self.snapshot = snapshot
        collection = snapshot.get("collection", "—")
        self.collection.setText(f"Szenensammlung: {collection}" +
            (" · Steuerung freigegeben" if collection == EVENT_COLLECTION else " · nur Lesen"))
        self.info.setText(f"OBS: {snapshot.get('version', '—')} | WebSocket: {snapshot.get('websocket', '—')}")
        self.current_scene.setText("Aktuell: " + (snapshot.get("scene") or "—"))
        for key, label, title in [("stream", self.stream_label, "Stream"), ("record", self.record_label, "Aufnahme")]:
            state = snapshot.get(key)
            label.setText(f"{title}: " + (("AKTIV · " + str(state.get("outputTimecode", ""))) if state and state.get("outputActive") else ("Offline" if state else "—")))
            label.setStyleSheet("color: #ff8ed4;" if state and state.get("outputActive") else "")
        self.fill(self.scenes, [s["sceneName"] for s in snapshot.get("scenes", [])], snapshot.get("scene"))
        self.fill(self.browsers, [s["inputName"] for s in snapshot.get("inputs", [])
                                 if s.get("inputKind") == "browser_source" or s.get("unversionedInputKind") == "browser_source"])
        self.fill(self.audio, sorted(snapshot.get("audio", {}), key=str.casefold))
        self.update_quick()
        audio = snapshot.get("audio", {}).get(self.audio.currentText())
        if audio != previous_audio or not audio:
            self.audio_values()
        self.update_controls()

    def audio_values(self):
        data = self.snapshot.get("audio", {}).get(self.audio.currentText())
        if not data:
            self.audio_state.setText("Warte auf Audioquellen …" if self.manager.ready else "Nicht verbunden.")
            return
        db = db_from_mul(data.get("inputVolumeMul", 0))
        self.audio_state.setText(("Stumm" if data.get("inputMuted") else "Ton an") +
            f" | zuletzt gelesen: {db:.1f} dB")
        self.mute.setText("Stumm")
        if not self.volume.isSliderDown():
            self.volume.setValue(max(-60, min(0, round(db))) if math.isfinite(db) else -60)

    def audio_selection(self):
        self.audio_values()
        self.update_controls()
        self.read_audio()

    def read_audio(self):
        if self.audio.currentText():
            self.manager.read_audio(self.audio.currentText())

    def update_controls(self, *_):
        if not hasattr(self, "reload"):
            return
        ready = self.manager.ready and bool(self.snapshot) and not self.busy
        write = ready and self.snapshot.get("collection") == EVENT_COLLECTION
        self.connect_button.setEnabled(self.manager.status == "Offline")
        self.disconnect_button.setEnabled(self.manager.status != "Offline")
        self.password.setEnabled(self.manager.status == "Offline")
        self.remember.setEnabled(self.manager.status == "Offline")
        self.auto.setEnabled(self.manager.status == "Offline")
        stream = self.snapshot.get("stream", {}).get("outputActive")
        record = self.snapshot.get("record", {}).get("outputActive")
        self.stream_start.setEnabled(write and stream is False)
        self.stream_stop.setEnabled(write and stream is True)
        self.record_start.setEnabled(write and record is False)
        self.record_stop.setEnabled(write and record is True)
        self.switch.setEnabled(write and bool(self.scenes.currentText()))
        self.technical.setEnabled(write and bool(self.find_technical()))
        selected = ready and bool(self.audio.currentText())
        self.scan.setEnabled(ready)
        self.read.setEnabled(selected)
        for widget in (self.volume, self.apply_volume, self.mute, self.unmute):
            widget.setEnabled(write and selected)
        self.reload.setEnabled(write and bool(self.browsers.currentText()))

    def confirm(self, title, text):
        return QMessageBox.question(self, title, text, QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def action(self, request, data):
        self.manager.action(request, data, self.snapshot.get("collection"))

    def output_action(self, request, question):
        if self.confirm("OBS bestätigen", question):
            self.action(request, {})

    def find_technical(self):
        return next((scene["sceneName"] for scene in self.snapshot.get("scenes", [])
                     if "technical difficulties" in scene["sceneName"].lower()), "")

    def switch_to(self, scene):
        if scene and self.confirm("Szene wechseln", f"Programmszene direkt auf\n{scene}\nwechseln?"):
            self.action("SetCurrentProgramScene", {"sceneName": scene})

    def change_scene(self):
        self.switch_to(self.scenes.currentText())

    def technical_scene(self):
        self.switch_to(self.find_technical())

    def set_volume(self):
        name = self.audio.currentText()
        if name:
            self.action("SetInputVolume", {"inputName": name, "inputVolumeDb": float(self.volume.value())})

    def set_mute(self, muted):
        name = self.audio.currentText()
        if name:
            self.action("SetInputMute", {"inputName": name, "inputMuted": muted})

    def refresh_browser(self):
        name = self.browsers.currentText()
        if name and self.confirm("Browserquelle aktualisieren", f"{name} neu laden? Das Widget kann kurz verschwinden oder seinen Zustand zurücksetzen."):
            self.action("PressInputPropertiesButton", {"inputName": name, "propertyName": "refreshnocache"})
