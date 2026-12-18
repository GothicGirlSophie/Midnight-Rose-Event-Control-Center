from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QProgressBar,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QStackedWidget,
    QButtonGroup,
    QScrollArea,
    QMessageBox,
    QPlainTextEdit,
)

from core.constants import (
    APP_NAME,
    APP_VERSION,
    APP_AUTHOR,
    EVENT_EDITION,
    EVENT_LOGO,
)
from services.system_monitor import SystemMonitor
from services.server_manager import ServerManager
from ui.server_page import ServerPage, color_status
from services.obs_manager import OBSManager
from ui.obs_page import OBSPage
from services.twitch_manager import TwitchManager
from ui.twitch_page import TwitchPage
from services.event_manager import EventManager
from ui.event_page import EventPage
from core.event_core import format_duration, PHASES


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle(f"{APP_NAME} | {APP_VERSION}")
        self.resize(1450, 900)
        self.setMinimumSize(1100, 720)

        self.monitor = SystemMonitor()
        self.servers = ServerManager(self)
        self.obs = OBSManager(self)
        self.twitch = TwitchManager(self)
        self.event_manager = EventManager(self.obs, self)
        self.metrics = {}
        self.twitch_snapshot = {}
        self.twitch_stats = {}
        self.server_status = {}

        self.build_ui()
        self.event_manager.changed.connect(self.update_event_dashboard)
        self.event_manager.emit()
        self.servers.changed.connect(self.update_server_status)
        self.servers.refresh()
        self.obs.status_changed.connect(self.update_obs_status)
        self.twitch.status_changed.connect(self.update_twitch_status)
        self.twitch.snapshot_changed.connect(self.update_twitch_snapshot)
        self.twitch.stats_changed.connect(self.update_twitch_stats)
        self.twitch.submit("stats_read")

        self.system_timer = QTimer(self)
        self.system_timer.timeout.connect(self.update_system)
        self.system_timer.start(1000)

        self.update_system()

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.pages = QStackedWidget()

        self.navigation = QButtonGroup(self)
        self.navigation.setExclusive(True)

        sidebar = self.create_sidebar()

        layout.addWidget(self.wrap_scroll(sidebar, sidebar=True))
        layout.addWidget(self.pages, 1)

        self.statusBar().showMessage(
            f"{APP_AUTHOR} | {APP_VERSION} | Development Mode"
        )

    def create_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(210)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(15, 20, 15, 20)
        layout.setSpacing(8)

        if EVENT_LOGO.exists():
            logo = QLabel()
            pixmap = QPixmap(str(EVENT_LOGO))
            logo.setPixmap(
                pixmap.scaled(
                    210,
                    145,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
            logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(logo)

        brand = QLabel("MIDNIGHT ROSE")
        brand.setObjectName("Brand")
        brand.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(brand)

        subtitle = QLabel("EVENT CONTROL CENTER")
        subtitle.setObjectName("Subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        layout.addSpacing(20)

        sections = [
            "Dashboard",
            "Twitch",
            "OBS Studio",
            "Server Manager",
            "Event Control",
            "Goals",
            "Community Chat",
            "Challenge Wheel",
            "Community Arena",
            "Dark Chronicle",
            "Statistics",
            "Settings",
            "Logs",
        ]

        for index, name in enumerate(sections):
            button = QPushButton(name)
            button.setObjectName("Navigation")
            button.setCheckable(True)

            self.navigation.addButton(button, index)
            layout.addWidget(button)

            if index == 0:
                self.pages.addWidget(self.wrap_scroll(self.create_dashboard()))
                button.setChecked(True)
            elif name == "Twitch":
                self.pages.addWidget(self.wrap_scroll(TwitchPage(self.twitch)))
            elif name == "OBS Studio":
                self.pages.addWidget(self.wrap_scroll(OBSPage(self.obs)))
            elif name == "Server Manager":
                self.pages.addWidget(self.wrap_scroll(ServerPage(self.servers)))
            elif name == "Event Control":
                self.event_page = EventPage(self.event_manager)
                self.pages.addWidget(self.wrap_scroll(self.event_page))
            elif name == "Logs":
                self.pages.addWidget(self.create_logs())
            else:
                self.pages.addWidget(self.create_placeholder(name))

        self.navigation.idClicked.connect(
            self.pages.setCurrentIndex
        )

        layout.addStretch()

        version = QLabel(APP_VERSION)
        version.setObjectName("Subtitle")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version)

        return sidebar

    def create_card(self):
        card = QFrame()
        card.setObjectName("Card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(8)

        return card, layout

    def create_metric(self, name, value):
        card, layout = self.create_card()

        label = QLabel(name)
        label.setObjectName("Subtitle")

        metric = QLabel(value)
        metric.setObjectName("Metric")

        layout.addWidget(label)
        layout.addWidget(metric)

        return card, metric

    def create_dashboard(self):
        page = QWidget()

        layout = QVBoxLayout(page)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(18)

        heading = QLabel("Event Dashboard")
        heading.setObjectName("Heading")
        layout.addWidget(heading)

        subtitle = QLabel(
            f"{EVENT_EDITION} | 24 Hours of Darkness"
        )
        subtitle.setObjectName("Subtitle")
        layout.addWidget(subtitle)

        timer_card, timer_layout = self.create_card()

        timer_title = QLabel("EVENT LAUFZEIT")
        timer_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.event_timer = QLabel("00:00:00")
        self.event_timer.setObjectName("Timer")
        self.event_timer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        progress = QProgressBar()
        progress.setRange(0, 86400)
        progress.setValue(0)
        self.event_progress = progress
        self.event_phase = QLabel("Event bereit")
        self.event_phase.setAlignment(Qt.AlignmentFlag.AlignCenter)

        timer_layout.addWidget(timer_title)
        timer_layout.addWidget(self.event_timer)
        timer_layout.addWidget(progress)
        timer_layout.addWidget(self.event_phase)

        layout.addWidget(timer_card)

        stats = QGridLayout()
        stats.setSpacing(12)

        metrics = [
            "Follower",
            "Subscriber",
            "Neue Follower",
            "Neue Subscriber",
        ]

        for index, name in enumerate(metrics):
            card, metric = self.create_metric(name, "—")
            stats.addWidget(card, 0, index)
            self.metrics[name] = metric

        layout.addLayout(stats)

        system_card, system_layout = self.create_card()

        system_layout.addWidget(QLabel("SYSTEM MONITOR"))

        self.cpu_label = QLabel("CPU: 0 %")
        self.cpu_bar = QProgressBar()

        self.ram_label = QLabel("RAM: 0 %")
        self.ram_bar = QProgressBar()

        system_layout.addWidget(self.cpu_label)
        system_layout.addWidget(self.cpu_bar)
        system_layout.addWidget(self.ram_label)
        system_layout.addWidget(self.ram_bar)

        layout.addWidget(system_card)

        status_card, status_layout = self.create_card()

        status_layout.addWidget(QLabel("VERBINDUNGSSTATUS"))

        services = [("obs", "OBS Studio"), ("twitch", "Twitch API")]
        services += [(key, spec.name) for key, spec in self.servers.specs.items()]
        for key, name in services:
            row = QHBoxLayout()
            row.addWidget(QLabel(name))
            row.addStretch()
            status = QLabel("Noch nicht eingerichtet" if key in ("obs", "twitch") else "Offline")
            status.setStyleSheet("color: #a68baa;")
            row.addWidget(status)
            status_layout.addLayout(row)
            if key in self.servers.specs or key in ("obs", "twitch"):
                self.server_status[key] = status
                if key in ("obs", "twitch"):
                    status.setText("Offline")

        layout.addWidget(status_card)

        buttons = QHBoxLayout()

        button = QPushButton("Event Control öffnen")
        button.clicked.connect(lambda: (self.navigation.button(4).setChecked(True), self.pages.setCurrentIndex(4)))
        buttons.addWidget(button)

        layout.addLayout(buttons)
        layout.addStretch()

        return page

    def update_event_dashboard(self, data):
        self.event_timer.setText(format_duration(data["elapsed"]))
        self.event_progress.setValue(data["elapsed"])
        phase = PHASES[data["phase"]].title if data["phase"] is not None else {"idle":"Bereit", "completed":"Abgeschlossen", "stopped":"Beendet"}.get(data["status"], "—")
        self.event_phase.setText(f"{phase} | Automatik: {'AKTIV' if data['armed'] else 'AUS'}")

    def create_placeholder(self, name):
        page = QWidget()

        layout = QVBoxLayout(page)
        layout.setContentsMargins(25, 25, 25, 25)

        title = QLabel(name)
        title.setObjectName("Heading")

        description = QLabel(
            "Dieses Modul befindet sich in Entwicklung."
        )
        description.setObjectName("Subtitle")

        layout.addWidget(title)
        layout.addWidget(description)
        layout.addStretch()

        return page

    def update_system(self):
        metrics = self.monitor.get_metrics()

        cpu = metrics["cpu_percent"]
        ram = metrics["ram_percent"]

        self.cpu_label.setText(f"CPU: {cpu:.1f} %")
        self.cpu_bar.setValue(int(cpu))

        self.ram_label.setText(
            f"RAM: {metrics['ram_used_gb']:.1f} / "
            f"{metrics['ram_total_gb']:.1f} GB"
        )

        self.ram_bar.setValue(int(ram))

    def wrap_scroll(self, widget, sidebar=False):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if sidebar:
            scroll.setFixedWidth(240)
        scroll.setWidget(widget)
        return scroll

    def update_server_status(self, key, state):
        if key in self.server_status:
            color_status(self.server_status[key], state)

    def update_obs_status(self, state):
        label = self.server_status["obs"]
        label.setText(state)
        label.setStyleSheet("color: #79e1ad;" if state == "Verbunden" else "color: #a68baa;")

    def update_twitch_status(self, state):
        self.server_status["twitch"].setText(state)
        self.server_status["twitch"].setStyleSheet("color: #79e1ad;" if state == "Verbunden" else "color: #a68baa;")

    def update_twitch_snapshot(self, snapshot):
        self.twitch_snapshot = snapshot
        self.refresh_twitch_metrics()

    def update_twitch_stats(self, stats):
        self.twitch_stats = stats
        self.refresh_twitch_metrics()

    def refresh_twitch_metrics(self):
        for name, value in {
            "Follower": self.twitch_snapshot.get("followers"),
            "Subscriber": self.twitch_snapshot.get("subscribers"),
            "Neue Follower": self.twitch_stats.get("new_followers"),
            "Neue Subscriber": None,
        }.items():
            self.metrics[name].setText(str(value) if value is not None else "—")

    def create_logs(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(25, 25, 25, 25)
        title = QLabel("Server Logs")
        title.setObjectName("Heading")
        layout.addWidget(title)
        log = QPlainTextEdit()
        log.setReadOnly(True)
        log.document().setMaximumBlockCount(1500)
        log_path = self.servers.log_dir / "servers.log"
        if log_path.is_file():
            try:
                with log_path.open("rb") as file:
                    file.seek(max(0, log_path.stat().st_size - 100000))
                    log.setPlainText(file.read().decode("utf-8", errors="replace"))
            except OSError:
                log.setPlainText("Logdatei konnte nicht gelesen werden.")
        self.servers.logged.connect(log.appendPlainText)
        layout.addWidget(log)
        return page

    def closeEvent(self, event):
        if self.event_manager.state["status"] == "running" or any(self.servers.running(key) for key in self.servers.specs):
            answer = QMessageBox.question(
                self, "Control Center schließen",
                "Die vom Control Center gestarteten Server werden beendet. "
                "OBS-Widgets können dadurch ausfallen. Die Szenenautomatik wird deaktiviert; ein laufender Eventtimer bleibt gespeichert. Wirklich schließen?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        if self.event_manager.preview_active:
            self.event_manager.disable_preview("Control Center wird geschlossen.")
        self.event_manager.hold("Control Center wird geschlossen.")
        self.event_manager.timer.stop()
        self.twitch.shutdown()
        self.obs.disconnect_obs()
        self.servers.shutdown()
        event.accept()
