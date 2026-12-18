from pathlib import Path

APP_NAME = "Midnight Rose Event Control Center"
APP_VERSION = "0.4.0-alpha"
APP_AUTHOR = "GothicGirlSophie"

EVENT_NAME = "24 Hours of Darkness"
EVENT_EDITION = "Silvester 2026 / 2027"
EVENT_DURATION = 24 * 60 * 60

BASE_DIR = Path(__file__).resolve().parents[1]
EVENT_ROOT = BASE_DIR.parent

ASSETS_DIR = BASE_DIR / "assets"
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"

EVENT_LOGO = EVENT_ROOT / "Assets" / "Logo" / "event_logo.png"
