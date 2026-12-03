import json
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).resolve().parent
else:
    BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_FILE = DATA_DIR / "settings.json"
DB_FILE = DATA_DIR / "db.json"
CONFIGS_DIR = BASE_DIR / "configs"
CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR = BASE_DIR / "static"
SINGBOX_EXE = BASE_DIR / "sing-box.exe"

class Settings:
    def __init__(self):
        self.port: int = 8000
        self.auto_startup: bool = False
        self.auto_start: bool = False
        self.minimize_to_tray: bool = True
        self.load()

    def load(self):
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.port = data.get("port", 8000)
                    self.auto_startup = data.get("auto_startup", data.get("auto_start", False))
                    self.auto_start = self.auto_startup
                    self.minimize_to_tray = data.get("minimize_to_tray", True)
            except Exception as e:
                print(f"[Settings] Error loading {CONFIG_FILE}: {e}")

    def save(self):
        try:
            with open(CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump({
                    "port": self.port,
                    "auto_startup": self.auto_startup,
                    "auto_start": self.auto_startup,
                    "minimize_to_tray": self.minimize_to_tray
                }, f, indent=2)
        except Exception as e:
            print(f"[Settings] Error saving {CONFIG_FILE}: {e}")

settings = Settings()
