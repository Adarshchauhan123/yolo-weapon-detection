import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Build paths
BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = BASE_DIR / "detection_captures"
OUTPUT_DIR.mkdir(exist_ok=True)

UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

# ═══════════════════════════════════════════════════════════════════════════════
#  SETTINGS
# ═══════════════════════════════════════════════════════════════════════════════

class Settings:
    # Model
    MODEL_PATH = os.getenv("WEAPON_MODEL_PATH", str(BASE_DIR / "best.pt"))
    DEVICE = os.getenv("WEAPON_DEVICE", "cuda") # cuda, cpu, cuda:0, etc.
    
    # Telegram
    TELEGRAM_BOT_TOKEN = os.getenv("WEAPON_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.getenv("WEAPON_CHAT_ID", "")
    
    # Source
    DEFAULT_SOURCE = os.getenv("WEAPON_SOURCE", "0")
    CAMERA_NAME = os.getenv("WEAPON_CAMERA_NAME", "DGX Cam-01")
    
    # Detection
    DEFAULT_CONF_THRESHOLD = float(os.getenv("WEAPON_CONF_THRESHOLD", "0.45"))
    YOLO_IMG_SIZE = 640
    
    # Tracker & Alerts
    REQUIRED_CONSECUTIVE = 3
    ALERT_COOLDOWN_SECS = 30
    IOU_TRACKER_THRESHOLD = 0.3
    
    # Class-specific config
    CLASS_CONF = {
        "knife":  0.40,
        "knives": 0.40,
        "gun":    0.50,
        "rifle":  0.50,
        "pistol": 0.50,
        "weapon": 0.45
    }

    # BGR Colors for bounding boxes
    CLASS_COLORS = {
        "knife":  (0, 200, 255),   # orange
        "knives": (0, 200, 255),
        "gun":    (0, 0, 255),     # red
        "rifle":  (0, 0, 200),     # dark red
        "pistol": (50, 50, 255),   # light red
        "weapon": (0, 100, 255),   # orange-red
    }
    DEFAULT_COLOR = (255, 100, 0)  # blue

    @staticmethod
    def canonical_weapon_label(raw_name: str) -> str:
        """Map model class name to a canonical weapon type."""
        name = raw_name.lower().strip()
        if "knife" in name or "knives" in name:
            return "knife"
        elif "rifle" in name:
            return "rifle"
        elif any(w in name for w in ["gun", "pistol", "revolver", "handgun"]):
            return "gun"
        return "weapon"

    @staticmethod
    def get_threat_level(weapon_type: str, confidence: float) -> tuple:
        """Return (threat_text, hex_color)"""
        if weapon_type in ("gun", "rifle"):
            if confidence > 0.80: return ("CRITICAL", "#FF0000")
            elif confidence > 0.60: return ("HIGH", "#FF6600")
            else: return ("MODERATE", "#FFAA00")
        else:
            if confidence > 0.80: return ("HIGH", "#FF6600")
            elif confidence > 0.60: return ("MODERATE", "#FFAA00")
            else: return ("LOW", "#00CC00")

settings = Settings()
