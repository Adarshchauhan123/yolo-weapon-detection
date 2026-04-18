import httpx
import logging
from datetime import datetime
from pathlib import Path
from backend.config import settings, OUTPUT_DIR

logger = logging.getLogger("alerter")


class TelegramAlerter:
    def __init__(self):
        self.bot_token = settings.TELEGRAM_BOT_TOKEN
        self.chat_id = settings.TELEGRAM_CHAT_ID
        self.cooldown = settings.ALERT_COOLDOWN_SECS
        self.last_alert_time = {}  # {weapon_type: timestamp}
        self.enabled = bool(self.bot_token and self.chat_id)

        logger.info("=" * 60)
        if self.enabled:
            masked = self.bot_token[:8] + "…" + self.bot_token[-4:]
            logger.info(f"✅ Telegram alerts ENABLED")
            logger.info(f"   Bot token: {masked}")
            logger.info(f"   Chat ID:   {self.chat_id}")
            logger.info(f"   Cooldown:  {self.cooldown}s per weapon type")
        else:
            logger.warning("⚠️  Telegram alerts DISABLED (no bot token / chat id).")
            logger.warning("   Create a .env file at project root with:")
            logger.warning("     WEAPON_BOT_TOKEN=123456:ABC-DEF...")
            logger.warning("     WEAPON_CHAT_ID=123456789")
            logger.warning("   (Message your bot first so it can send you messages.)")
        logger.info("=" * 60)

    async def test_connection(self) -> dict:
        """
        Probe Telegram: getMe + sendMessage. Returns a diagnostic dict
        so the UI / API can show a real error message.
        """
        if not self.bot_token or not self.chat_id:
            return {
                "ok": False,
                "error": "WEAPON_BOT_TOKEN or WEAPON_CHAT_ID is not set in .env",
                "enabled": False,
            }

        async with httpx.AsyncClient() as client:
            try:
                me = await client.get(
                    f"https://api.telegram.org/bot{self.bot_token}/getMe", timeout=10
                )
                if not me.is_success:
                    return {
                        "ok": False,
                        "error": f"getMe failed ({me.status_code}): {me.text}",
                        "enabled": self.enabled,
                    }
                bot_info = me.json().get("result", {})

                send = await client.post(
                    f"https://api.telegram.org/bot{self.bot_token}/sendMessage",
                    data={
                        "chat_id": self.chat_id,
                        "text": "✅ <b>Sentinel test alert</b>\nTelegram connection works!",
                        "parse_mode": "HTML",
                    },
                    timeout=10,
                )
                if not send.is_success:
                    return {
                        "ok": False,
                        "error": f"sendMessage failed ({send.status_code}): {send.text}",
                        "bot": bot_info,
                        "enabled": self.enabled,
                    }
                return {"ok": True, "bot": bot_info, "enabled": self.enabled}
            except Exception as e:
                return {"ok": False, "error": str(e), "enabled": self.enabled}

    async def send_alert(self, weapon_type: str, confidence: float,
                         capture_path: Path, camera_name: str, threat_level: str):
        if not self.enabled:
            logger.info(f"[SIMULATED ALERT] {weapon_type.upper()} "
                        f"({confidence:.1%}) on {camera_name} — "
                        f"configure WEAPON_BOT_TOKEN + WEAPON_CHAT_ID to enable real alerts.")
            return False

        # Cooldown check
        now = datetime.now().timestamp()
        if weapon_type in self.last_alert_time:
            if now - self.last_alert_time[weapon_type] < self.cooldown:
                logger.info(f"Alert suppressed (cooldown): {weapon_type}")
                return False

        self.last_alert_time[weapon_type] = now
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        alert_text = (
            f"🚨 <b>WEAPON ALERT</b> 🚨\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📹 Camera: <b>{camera_name}</b>\n"
            f"🔫 Weapon: <b>{weapon_type.upper()}</b>\n"
            f"📊 Confidence: <b>{confidence:.1%}</b>\n"
            f"⚠️ Threat Level: <b>{threat_level}</b>\n"
            f"🕐 Timestamp: {timestamp}\n"
            f"━━━━━━━━━━━━━━━━━━━━"
        )

        async with httpx.AsyncClient() as client:
            try:
                # 1. Send text
                url_msg = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
                r = await client.post(url_msg, data={
                    "chat_id": self.chat_id,
                    "text": alert_text,
                    "parse_mode": "HTML"
                }, timeout=10)

                if not r.is_success:
                    logger.error(f"Telegram sendMessage failed: {r.status_code} {r.text}")
                    self.last_alert_time[weapon_type] = 0
                    return False

                # 2. Send photo
                photo_ok = False
                if capture_path and Path(capture_path).exists():
                    url_photo = f"https://api.telegram.org/bot{self.bot_token}/sendPhoto"
                    with open(capture_path, "rb") as f:
                        files = {"photo": f}
                        data = {
                            "chat_id": self.chat_id,
                            "caption": f"🚨 {weapon_type.upper()} detected "
                                       f"({confidence:.1%}) — {timestamp}",
                            "parse_mode": "HTML"
                        }
                        r_photo = await client.post(url_photo, data=data,
                                                    files=files, timeout=20)
                        photo_ok = r_photo.is_success
                        if not photo_ok:
                            logger.warning(
                                f"Telegram sendPhoto failed: {r_photo.status_code} {r_photo.text}"
                            )

                logger.info(f"✅ Telegram alert sent for {weapon_type} (Photo: {photo_ok})")
                return True
            except Exception as e:
                logger.error(f"Failed to send Telegram alert: {e}")
                self.last_alert_time[weapon_type] = 0
                return False
