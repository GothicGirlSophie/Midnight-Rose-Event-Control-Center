from datetime import timedelta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QProgressBar, QComboBox, QMessageBox, QSlider, QCheckBox, QPlainTextEdit, QApplication)
from core.event_core import PHASES, START, END, DURATION, phase_time, format_duration, now, phase_index
from services.obs_manager import EVENT_COLLECTION
from core.preview_core import preview_index

class EventPage(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.last_names = None
        self.rows = []
        root = QVBoxLayout(self)
        root.setContentsMargins(25, 25, 25, 25)
        root.setSpacing(14)
        title = QLabel("Event Control")
        title.setObjectName("Heading")
        root.addWidget(title)
        root.addWidget(QLabel("31.12.2026 · 12:00  —  01.01.2027 · 12:00 MEZ"))

        card, layout = self.card(root)
        self.status = QLabel("Bereit")
        self.status.setObjectName("Metric")
        layout.addWidget(self.status)
        self.clock = QLabel("00:00:00")
        self.clock.setObjectName("Timer")
        layout.addWidget(self.clock)
        self.progress = QProgressBar()
        self.progress.setRange(0, DURATION)
        layout.addWidget(self.progress)
        self.phase = QLabel("—")
        self.phase.setWordWrap(True)
        layout.addWidget(self.phase)
        row = QHBoxLayout()
        self.start = self.button(row, "Event starten + Automatik", self.start_event)
        self.hold = self.button(row, "Automatik pausieren", lambda: manager.hold())
        self.resume = self.button(row, "Automatik freigeben", self.resume_event)
        self.stop = self.button(row, "Event beenden", self.stop_event)
        layout.addLayout(row)
        layout.addWidget(self.label("Die Uhr folgt dem festen 24h-Zeitraum. Kein automatischer Streamstart/-stopp. Nach Neustart oder Verbindungsverlust bleibt die Automatik aus."))

        card, layout = self.card(root)
        layout.addWidget(QLabel("ZEITPLAN · SZENENZUORDNUNG"))
        layout.addWidget(self.label("Vorschlag für die Tagesplanung. Szenen werden anhand ihrer Nummer ermittelt; alle Zuordnungen vor dem Start kontrollieren. BRB und Technical sind manuell."))
        for index, p in enumerate(PHASES):
            row = QHBoxLayout()
            label = QLabel(f"{phase_time(p)}  |  {p.title}")
            label.setMinimumWidth(295)
            combo = QComboBox()
            combo.setMinimumWidth(210)
            combo.currentIndexChanged.connect(lambda _, c=combo, n=p.number: self.mapping_changed(c, n))
            button = self.button(row, "Jetzt wechseln", lambda _, n=p.number: self.manual(n))
            row.insertWidget(0, combo, 1)
            row.insertWidget(0, label)
            layout.addLayout(row)
            self.rows.append((p.number, label, combo, button))
        row = QHBoxLayout()
        self.brb = self.button(row, "09 – BRB", lambda: self.manual("09"))
        self.tech = self.button(row, "13 – Technical Difficulties", lambda: self.manual("13"))
        layout.addLayout(row)
        self.connection = QLabel("")
        self.connection.setWordWrap(True)
        layout.addWidget(self.connection)

        card, layout = self.card(root)
        layout.addWidget(QLabel("GLOBAL EVENT TEST MODE"))
        layout.addWidget(self.label("Offline-Test: HTML-Widgets folgen der simulierten Zeit. OBS-Szenenwechsel optional; keine echten Twitch-Daten werden verändert."))
        row = QHBoxLayout()
        self.preview_start = self.button(row, "Testmodus starten", self.start_preview)
        self.preview_stop = self.button(row, "Testmodus beenden", lambda: manager.disable_preview())
        self.play = self.button(row, "Zeit abspielen", manager.toggle_playback)
        layout.addLayout(row)
        self.preview_scenes = QCheckBox("OBS-Szenen automatisch im Test wechseln")
        self.preview_scenes.toggled.connect(manager.set_preview_scenes)
        layout.addWidget(self.preview_scenes)
        self.preview_status = QLabel("TESTMODUS AUS")
        layout.addWidget(self.preview_status)
        self.simulation = QSlider(Qt.Orientation.Horizontal)
        self.simulation.setRange(0, DURATION)
        self.simulation.setSingleStep(1)
        self.simulation.setPageStep(60)
        self.simulation.valueChanged.connect(self.simulate)
        self.simulation_label = QLabel("")
        self.simulation_label.setWordWrap(True)
        layout.addWidget(self.simulation)
        layout.addWidget(self.simulation_label)
        self.simulate(0)
        row = QHBoxLayout()
        for title, second in [("23:59:50", 43190), ("Mitternacht", 43200), ("Sleep 02:00", 50400), ("Awakening 09:00", 75600), ("Ende", 86400)]:
            self.button(row, title, lambda _, m=second: self.simulation.setValue(m))
        layout.addLayout(row)

        card, layout = self.card(root)
        layout.addWidget(QLabel("OBS · WIDGET-UPDATE"))
        layout.addWidget(self.label("Einmalig vorhandene Widgets aktualisieren (mit Backup). Bestehende URLs, HTML-Designs und OBS-Positionen bleiben erhalten. Server 8765, 8769 und 8770 müssen laufen." ))
        row = QHBoxLayout()
        self.install = self.button(row, "Widgets aktualisieren", self.install_widgets)
        self.button(row, "URL kopieren", lambda: QApplication.clipboard().setText("http://127.0.0.1:8765/Timer/index.html"))
        layout.addLayout(row)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(150)
        self.log.document().setMaximumBlockCount(100)
        layout.addWidget(self.log)
        root.addStretch()
        manager.notice.connect(self.log.appendPlainText)
        manager.changed.connect(self.render)
        manager.emit()

    @staticmethod
    def card(root):
        card = QFrame()
        card.setObjectName("Card")
        layout = QVBoxLayout(card)
        root.addWidget(card)
        return card, layout

    @staticmethod
    def label(value):
        label = QLabel(value)
        label.setObjectName("Subtitle")
        label.setWordWrap(True)
        return label

    @staticmethod
    def button(row, text, slot):
        b = QPushButton(text)
        b.clicked.connect(slot)
        row.addWidget(b)
        return b

    def confirm(self, title, message):
        return QMessageBox.question(self, title, message, QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def install_widgets(self):
        if self.confirm("Widgets aktualisieren?", "Timer, Countdown, Feuerwerk, Goals und Statistik-JavaScript werden aktualisiert. Die Originaldateien werden im Backups-Ordner gesichert. OBS-Browserquellen danach aktualisieren."):
            self.manager.install_widget()

    def start_preview(self):
        if self.confirm("Offline-Test starten?", "OBS muss offline sein und darf nicht aufnehmen. Testwerte sind in den Widgets sichtbar. Nicht direkt in OBS live gehen, bevor der Testmodus beendet ist."):
            self.manager.enable_preview()

    def start_event(self):
        if self.confirm("Event wirklich starten?",
            "Die Szenenautomatik wird sofort aktiv. Sie wechselt auch um 02:00 in Sleep Sanctuary und um 09:00 in The Awakening. "
            "Vorher unbedingt Kamera/Mikrofon und Moderation in beiden Szenen prüfen. "
            "Der Stream wird nicht automatisch gestartet. Der Zeitplan beginnt fest um 12:00 MEZ; ein späterer Start verkürzt die verbleibende Zeit."):
            self.manager.start()

    def resume_event(self):
        if self.confirm("Automatik freigeben?",
            "Die aktuell geplante Szene wird sofort angewendet. Weitere Wechsel erfolgen automatisch, auch Sleep und Awakening. Fortfahren?"):
            self.manager.arm()

    def stop_event(self):
        if self.confirm("Event beenden?", "Timer endgültig stoppen und Szenenautomatik deaktivieren? Der OBS-Stream läuft weiter."):
            self.manager.stop()

    def manual(self, number):
        scene = self.manager.scene(number)
        if scene and self.confirm("Szene wechseln?", f"Zu {scene} wechseln und Automatik pausieren?"):
            self.manager.manual(number)

    def mapping_changed(self, combo, number):
        if combo.currentIndex() >= 0:
            self.manager.map_scene(number, combo.currentData() or "")

    def render(self, data):
        status = data["status"]
        self.status.setText({"idle":"Bereit", "running":"Event läuft", "stopped":"Event beendet", "completed":"24 Stunden abgeschlossen"}[status])
        self.clock.setText(format_duration(data["elapsed"]))
        self.progress.setValue(data["elapsed"])
        idx = data["phase"]
        next_text = phase_time(PHASES[idx+1]) + " · " + PHASES[idx+1].title if idx is not None and idx+1 < len(PHASES) else "12:00 · Event-Ende"
        name = PHASES[idx].title if idx is not None else "—"
        self.phase.setText(f"Aktuelle Phase: {name} | Nächste: {next_text if idx is not None else '—'} | Automatik: {'AKTIV' if data['armed'] else 'AUS'}")
        preview = data["preview_active"]
        self.preview_start.setEnabled(not preview and data["offline"] and status != "running" and not data["armed"] and not data["inflight"] and not data["error"])
        self.preview_stop.setEnabled(preview)
        self.play.setEnabled(preview)
        self.play.setText("Zeit pausieren" if data["preview_playing"] else "Zeit abspielen")
        if preview and self.simulation.value() != data["preview_position"]:
            self.simulation.blockSignals(True)
            self.simulation.setValue(data["preview_position"])
            self.simulation.blockSignals(False)
            self.show_simulation(data["preview_position"])
        self.preview_scenes.blockSignals(True)
        self.preview_scenes.setChecked(data["preview_scenes"])
        self.preview_scenes.blockSignals(False)
        self.preview_scenes.setEnabled(preview)
        self.preview_status.setText("TESTMODUS AKTIV · Widget-Vorschau" if preview else "TESTMODUS AUS · Regler nur lokale Vorschau")
        self.install.setEnabled(not preview and status != "running" and data["offline"] and not data["error"])
        unlocked = not preview and not data["armed"] and not data["inflight"] and not data["error"]
        self.start.setEnabled(status == "idle" and data["ready"] and unlocked and START <= now() < END)
        self.hold.setEnabled(data["armed"])
        self.resume.setEnabled(status == "running" and data["ready"] and unlocked)
        self.stop.setEnabled(status == "running" and not data["error"])
        names = data["scenes"]
        signature = (tuple(names), tuple(sorted(self.manager.state["mapping"].items())))
        if signature != self.last_names:
            self.last_names = signature
            for number, label, combo, button in self.rows:
                combo.blockSignals(True)
                combo.clear()
                guessed = self.manager.scene(number)
                combo.addItem("Automatisch nach Nummer" + (f": {guessed}" if guessed and number not in self.manager.state["mapping"] else ""), "")
                for n in names:
                    combo.addItem(n, n)
                current = self.manager.state["mapping"].get(number)
                if current is not None and current not in names:
                    combo.addItem(f"FEHLT: {current}", current)
                combo.setCurrentIndex(max(0, combo.findData(current or "")))
                combo.blockSignals(False)
        for i, (number, label, combo, button) in enumerate(self.rows):
            label.setStyleSheet("color: #ff84d2; font-weight: bold;" if i == idx else "")
            combo.setEnabled(unlocked and bool(names))
            button.setEnabled(bool(self.manager.scene(number)) and not data["inflight"] and not data["error"] and not preview)
        self.brb.setEnabled(bool(self.manager.scene("09")) and not data["inflight"] and not preview)
        self.tech.setEnabled(bool(self.manager.scene("13")) and not data["inflight"] and not preview)
        self.connection.setText(data["error"] or data["widget_error"] or ("Alle Event-Szenen zugeordnet." if data["ready"] else f"OBS verbinden und Szenen prüfen: {EVENT_COLLECTION}"))

    def simulate(self, second):
        self.manager.set_preview(second)
        self.show_simulation(second)

    def show_simulation(self, second):
        at = START + timedelta(seconds=second)
        idx = preview_index(second)
        self.simulation_label.setText(f"Vorschau: {at:%d.%m. %H:%M:%S} MEZ | {format_duration(second)} | " +
            (PHASES[idx].title if idx is not None else "Event abgeschlossen"))
