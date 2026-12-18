from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QLineEdit, QCheckBox, QComboBox, QMessageBox, QPlainTextEdit
)


class TwitchPage(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.settings = QSettings("GothicGirlSophie", "MidnightRoseControlCenter")
        self.snapshot = {}
        self.stats = {}
        self.activation = {}
        self.state = "Offline"
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(25, 25, 25, 25)
        self.layout.setSpacing(10)
        heading = QLabel("Twitch")
        heading.setObjectName("Heading")
        self.layout.addWidget(heading)
        self.status = QLabel("Offline")
        self.status.setObjectName("Metric")
        self.layout.addWidget(self.status)

        card = self.card("TWITCH OAUTH · GOTHICGIRLSOPHIE")
        row = QHBoxLayout()
        self.client = QLineEdit(self.settings.value("twitch/client_id", "", type=str))
        self.client.setPlaceholderText("Client ID deiner Public Twitch App")
        row.addWidget(self.client, 1)
        self.login = self.button(row, "Anmelden", self.login_start)
        self.restore = self.button(row, "Anmeldung laden", self.restore_login)
        self.logout = self.button(row, "Trennen / Abmelden", lambda: manager.submit("logout", self.client.text()))
        card.addLayout(row)
        row = QHBoxLayout()
        self.remember = QCheckBox("Tokens sicher im Keyring speichern")
        self.subs = QCheckBox("Optional: Sub-Leserecht (Affiliate/Partner)")
        row.addWidget(self.remember)
        row.addWidget(self.subs)
        card.addLayout(row)
        self.device = QLabel("Für die Anmeldung wird eine eigene Public Twitch App benötigt.")
        self.device.setWordWrap(True)
        card.addWidget(self.device)
        row = QHBoxLayout()
        self.open_activation = self.button(row, "Twitch-Aktivierung öffnen", self.open_code)
        self.copy_code = self.button(row, "Code kopieren", self.copy)
        self.button(row, "Developer Console", lambda: QDesktopServices.openUrl(QUrl("https://dev.twitch.tv/console/apps")))
        card.addLayout(row)

        card = self.card("KANALSTATUS")
        row = QHBoxLayout()
        self.channel = QLabel("Kanal: —")
        self.kind = QLabel("Status: —")
        self.live = QLabel("Stream: —")
        for label in (self.channel, self.kind, self.live):
            row.addWidget(label, 1)
        self.refresh = self.button(row, "Aktualisieren", lambda: manager.submit("refresh"))
        card.addLayout(row)
        row = QHBoxLayout()
        self.followers = QLabel("—")
        self.subscribers = QLabel("—")
        self.viewers = QLabel("—")
        for title, metric in (("Follower", self.followers), ("Subs", self.subscribers), ("Zuschauer", self.viewers)):
            col = QVBoxLayout()
            col.addWidget(QLabel(title))
            metric.setObjectName("Metric")
            col.addWidget(metric)
            row.addLayout(col, 1)
        card.addLayout(row)
        self.eventsub = QLabel("EventSub: Offline")
        card.addWidget(self.eventsub)

        card = self.card("STREAM-INFORMATIONEN")
        self.current = QLabel("Aktueller Titel: —")
        self.current.setWordWrap(True)
        card.addWidget(self.current)
        self.title = QLineEdit()
        self.title.setMaxLength(140)
        self.title.setPlaceholderText("Neuer Streamtitel (optional)")
        card.addWidget(self.title)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Kategorie suchen")
        row.addWidget(self.query, 1)
        self.search = self.button(row, "Suchen", lambda: self.manager.submit("search", self.query.text()))
        card.addLayout(row)
        row = QHBoxLayout()
        self.categories = QComboBox()
        self.categories.addItem("Kategorie unverändert", None)
        row.addWidget(self.categories, 1)
        self.save = self.button(row, "Änderungen bestätigen", self.update_channel)
        card.addLayout(row)

        card = self.card("EVENT-STATISTIKEN & OBS-WIDGETS")
        self.stats_label = QLabel("Erfassung noch nicht gestartet.")
        self.stats_label.setWordWrap(True)
        card.addWidget(self.stats_label)
        row = QHBoxLayout()
        self.start_stats = self.button(row, "Neue Erfassung starten", self.start_event)
        self.stop_stats = self.button(row, "Erfassung beenden", self.stop_event)
        card.addLayout(row)
        self.sync = QCheckBox("Live-Daten in Goals und Final Midnight Stats schreiben")
        self.sync.toggled.connect(self.toggle_sync)
        card.addWidget(self.sync)
        hint = QLabel("Erfassung und Overlay-Sync sind unabhängig vom Livestream. Follower-Events zählen ab Erfassungsstart. Keine rückwirkenden Events bei Verbindungsverlust. Subs-Ziel bleibt manuell, wenn Twitch keine Sub-Zahl liefert.")
        hint.setWordWrap(True)
        hint.setObjectName("Subtitle")
        card.addWidget(hint)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(120)
        self.log.setMinimumHeight(100)
        self.layout.addWidget(self.log)
        self.layout.addStretch()

        manager.status_changed.connect(self.show_status)
        manager.snapshot_changed.connect(self.show_snapshot)
        manager.device_changed.connect(self.show_device)
        manager.categories_changed.connect(self.show_categories)
        manager.notice.connect(self.log.appendPlainText)
        manager.eventsub_changed.connect(self.show_eventsub)
        manager.stats_changed.connect(self.show_stats)
        manager.sync_changed.connect(self.set_sync)
        self.update_controls()
        manager.submit("stats_read")

    def card(self, title):
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(15, 10, 15, 10)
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

    def confirm(self, title, text):
        return QMessageBox.question(self, title, text, QMessageBox.StandardButton.Yes |
            QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def client_id(self):
        value = self.client.text().strip()
        if not (10 <= len(value) <= 100 and value.isascii() and value.isalnum()):
            self.log.appendPlainText("Bitte eine gültige Twitch Client ID eintragen (kein Secret).")
            return None
        self.settings.setValue("twitch/client_id", value)
        return value

    def login_start(self):
        client = self.client_id()
        if client:
            self.show_status("Anmeldung läuft")
            self.manager.submit("login", client, self.remember.isChecked(), self.subs.isChecked())

    def restore_login(self):
        client = self.client_id()
        if client:
            self.show_status("Gespeicherte Anmeldung laden")
            self.manager.submit("restore", client)

    def show_eventsub(self, state):
        self.eventsub.setText("EventSub: " + state)

    def show_status(self, state):
        self.state = state
        self.status.setText(state)
        self.status.setStyleSheet("color: #79e1ad;" if state == "Verbunden" else "color: #d998cb;")
        self.update_controls()

    def show_snapshot(self, snapshot):
        self.snapshot = snapshot
        if not snapshot:
            self.channel.setText("Kanal: —")
            self.kind.setText("Status: —")
            self.live.setText("Stream: —")
            self.current.setText("Aktueller Titel: —")
            for label in (self.followers, self.subscribers, self.viewers):
                label.setText("—")
        else:
            self.channel.setText("Kanal: " + snapshot["display_name"])
            self.kind.setText("Status: " + (snapshot["broadcaster_type"].capitalize() or "Kein Affiliate/Partner"))
            self.live.setText("Stream: " + ("LIVE" if snapshot["live"] else "Offline"))
            self.followers.setText(str(snapshot["followers"]))
            self.subscribers.setText(str(snapshot["subscribers"]) if snapshot["subscribers"] is not None else "—")
            self.viewers.setText(str(snapshot["viewers"]))
            self.current.setText(f"Aktuell: {snapshot['title']} | {snapshot['category']}")
        self.update_controls()

    def show_device(self, data):
        self.activation = data
        self.device.setText("Twitch-Aktivierungscode: " + data["code"] if data else "Twitch-Anmeldung über Device Code.")
        self.update_controls()

    def open_code(self):
        if self.activation:
            QDesktopServices.openUrl(QUrl(self.activation["url"]))

    def copy(self):
        if self.activation:
            QApplication.clipboard().setText(self.activation["code"])

    def show_categories(self, categories):
        self.categories.clear()
        self.categories.addItem("Kategorie unverändert", None)
        for category in categories:
            self.categories.addItem(category["name"], category["id"])

    def update_channel(self):
        title = self.title.text().strip() or None
        category = self.categories.currentData()
        if not title and not category:
            return
        if self.confirm("Kanal ändern", f"Streamtitel: {title or 'unverändert'}\nKategorie: {self.categories.currentText()}\nÄnderungen an Twitch senden?"):
            self.manager.submit("update_channel", title, category)

    def show_stats(self, stats):
        self.stats = stats
        if stats.get("new_followers") is None:
            self.stats_label.setText("Erfassung noch nicht gestartet.")
        else:
            self.stats_label.setText(("Erfassung aktiv" if stats["active"] else "Erfassung beendet") +
                f" | Follower-Events: {stats['new_followers']} | Netto-Follower: {stats['net_followers']} | Unterbrechungen: {stats['gaps']}")
        self.update_controls()

    def start_event(self):
        if self.confirm("Erfassung starten", "Eine neue Statistik-Sitzung starten? Eine vorherige Sitzung wird archiviert. Dies startet keinen Stream."):
            self.manager.submit("stats_start")

    def stop_event(self):
        if self.confirm("Erfassung beenden", "Follower-Event-Erfassung beenden? Der Livestream bleibt unverändert."):
            self.manager.submit("stats_stop")

    def toggle_sync(self, enabled):
        if enabled and not self.confirm("OBS-Widgets aktualisieren",
                                       "Echte Twitch-Followerzahlen in goals.json und stats.json schreiben und den Stats-Testmodus deaktivieren?"):
            self.set_sync(False)
            return
        self.manager.submit("sync", enabled)

    def set_sync(self, enabled):
        self.sync.blockSignals(True)
        self.sync.setChecked(enabled)
        self.sync.blockSignals(False)

    def update_controls(self):
        if not hasattr(self, "sync"):
            return
        offline = self.state == "Offline"
        connected = self.state == "Verbunden" and bool(self.snapshot)
        self.login.setEnabled(offline)
        self.restore.setEnabled(offline)
        self.client.setEnabled(offline)
        self.remember.setEnabled(offline)
        self.subs.setEnabled(offline)
        self.logout.setEnabled(not offline or bool(self.client.text()))
        self.open_activation.setEnabled(bool(self.activation))
        self.copy_code.setEnabled(bool(self.activation))
        for button in (self.refresh, self.search, self.save, self.sync):
            button.setEnabled(connected)
        self.start_stats.setEnabled(connected and not self.stats.get("active"))
        self.stop_stats.setEnabled(bool(self.stats.get("active")))
