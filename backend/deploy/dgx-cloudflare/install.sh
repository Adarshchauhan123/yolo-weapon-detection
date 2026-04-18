#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
#  Sentinel — DGX + Cloudflare Tunnel installer
#  Run with: bash install.sh
# ═══════════════════════════════════════════════════════════════════════

set -e

echo ""
echo "🛡️  Sentinel DGX installer"
echo "═══════════════════════════════════════════════"

# ───── 1. Verify we're in the project root ─────
if [[ ! -d "backend" || ! -d "frontend" ]]; then
    echo "❌ Run this script from the project root (the folder containing backend/ and frontend/)."
    exit 1
fi

# ───── 2. Install Python deps ─────
echo ""
echo "▸ Installing Python dependencies…"
pip install --user \
    fastapi "uvicorn[standard]" python-multipart python-dotenv httpx \
    ultralytics opencv-python-headless numpy

# ───── 3. Prompt for .env creation ─────
if [[ ! -f ".env" ]]; then
    echo ""
    echo "▸ Creating .env file…"
    read -rp "  Telegram bot token: " BOT_TOKEN
    read -rp "  Telegram chat id: " CHAT_ID
    read -rp "  GPU device (default cuda:0): " DEVICE
    DEVICE=${DEVICE:-cuda:0}

    cat > .env <<EOF
WEAPON_BOT_TOKEN=${BOT_TOKEN}
WEAPON_CHAT_ID=${CHAT_ID}
WEAPON_DEVICE=${DEVICE}
WEAPON_CAMERA_NAME=DGX Sentinel
EOF
    echo "  ✅ .env created."
else
    echo "▸ .env already exists, skipping."
fi

# ───── 4. Check for cloudflared ─────
if ! command -v cloudflared &> /dev/null; then
    echo ""
    echo "▸ Installing cloudflared…"
    curl -L --output /tmp/cloudflared.deb \
        https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64.deb
    sudo dpkg -i /tmp/cloudflared.deb
    rm /tmp/cloudflared.deb
    echo "  ✅ cloudflared installed."
else
    echo "▸ cloudflared already installed."
fi

# ───── 5. Quick test ─────
echo ""
echo "▸ Testing the app starts correctly…"
timeout 15 python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8765 &
APP_PID=$!
sleep 8
if curl -sf http://127.0.0.1:8765/api/status > /dev/null; then
    echo "  ✅ App starts OK."
else
    echo "  ⚠️  App didn't respond. Check logs before proceeding."
fi
kill $APP_PID 2>/dev/null || true

echo ""
echo "═══════════════════════════════════════════════"
echo "  ✅ Base install complete!"
echo ""
echo "  Next steps (read SETUP.md for the full walkthrough):"
echo "    1. cloudflared tunnel login"
echo "    2. cloudflared tunnel create sentinel"
echo "    3. Create the tunnel config (~/.cloudflared/config.yml)"
echo "    4. cloudflared tunnel route dns sentinel your-subdomain.yourdomain.com"
echo "    5. Edit the .service files (replace YOUR_USERNAME) and install them"
echo "    6. sudo systemctl enable --now sentinel cloudflared-sentinel"
echo "═══════════════════════════════════════════════"
