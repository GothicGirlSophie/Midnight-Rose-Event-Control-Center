from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QPlainTextEdit
)


COLORS = {
    "Aktiv (eigener Prozess)": "#79e1ad",
    "Extern belegt": "#f0c475",
    "Startet": "#caa3ff",
    "Stoppt": "#caa3ff",
    "Fehler": "#ff818c",
    "Port nicht erreichbar": "#ff818c",
    "Datei fehlt": "#ff818c",
    "Offline": "#a68baa",
}


def color_status(label, state):
    label.setText(state)
    label.setStyleSheet(f"color: {COLORS.get(state, '#a68baa')};")


class ServerPage(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager = manager
        self.rows = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(12)
        title = QLabel("Server Manager")
        title.setObjectName("Heading")
        layout.addWidget(title)
        description = QLabel("6 lokale Dienste · bestehende OBS-Adressen · manuelle Steuerung")
        description.setObjectName("Subtitle")
        description.setWordWrap(True)
        layout.addWidget(description)

        actions = QHBoxLayout()
        start = QPushButton("Alle starten")
        start.clicked.connect(manager.start_all)
        stop = QPushButton("Eigene Server stoppen")
        stop.clicked.connect(manager.stop_all)
        refresh = QPushButton("Aktualisieren")
        refresh.clicked.connect(manager.refresh)
        for button in (start, stop, refresh):
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)

        for key, spec in manager.specs.items():
            card = QFrame()
            card.setObjectName("Card")
            row = QHBoxLayout(card)
            row.setContentsMargins(12, 8, 12, 8)
            labels = QVBoxLayout()
            labels.setSpacing(3)
            name = QLabel(spec.name)
            name.setStyleSheet("font-weight: bold; color: #ffb9e5;")
            url = QLabel(f"127.0.0.1:{spec.port}")
            url.setObjectName("Subtitle")
            url.setToolTip(spec.url)
            labels.addWidget(name)
            labels.addWidget(url)
            row.addLayout(labels, 1)
            status = QLabel("Offline")
            status.setMinimumWidth(150)
            row.addWidget(status)
            buttons = {}
            for action, callback in (
                ("Start", lambda checked=False, k=key: manager.start(k)),
                ("Stop", lambda checked=False, k=key: self.stop(k)),
                ("Restart", lambda checked=False, k=key: manager.restart(k)),
                ("Öffnen", lambda checked=False, u=spec.url: QDesktopServices.openUrl(QUrl(u))),
            ):
                button = QPushButton(action)
                button.setObjectName("CompactButton")
                button.clicked.connect(callback)
                row.addWidget(button)
                buttons[action] = button
            self.rows[key] = (status, buttons)
            layout.addWidget(card)

        log_title = QLabel("Live-Serverlog")
        log_title.setStyleSheet("font-weight: bold;")
        layout.addWidget(log_title)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.document().setMaximumBlockCount(1000)
        self.log.setMinimumHeight(120)
        layout.addWidget(self.log, 1)
        manager.changed.connect(self.update_row)
        manager.logged.connect(self.log.appendPlainText)
        for key in manager.specs:
            self.update_row(key, manager.state(key))

    def stop(self, key):
        self.manager.restarting.discard(key)
        self.manager.stop(key)

    def update_row(self, key, state):
        status, buttons = self.rows[key]
        color_status(status, state)
        own = self.manager.running(key)
        stopping = state == "Stoppt"
        available = state in ("Offline", "Fehler")
        buttons["Start"].setEnabled(available)
        buttons["Stop"].setEnabled(own and not stopping)
        buttons["Restart"].setEnabled(own and not stopping)
        buttons["Öffnen"].setEnabled(state in ("Aktiv (eigener Prozess)", "Extern belegt"))
