# DGX + Cloudflare Tunnel — Step-by-Step Setup

**What you'll get:** A permanent public URL like `https://sentinel.yourdomain.com` that runs entirely on your DGX. Full GPU speed (30+ FPS), free forever, HTTPS included. After setup, it auto-starts on boot and survives crashes — you'll never manually launch it again.

**Time needed:** ~30 minutes (one-time).

**Prerequisites:** A domain name managed by Cloudflare (free account at cloudflare.com). If you don't have a domain, you can still use Cloudflare's free subdomain option.

---

## Step 1 — Prepare the DGX

SSH into your DGX:

```bash
ssh yourname@dgx-server
```

Clone your project (or copy it over):

```bash
cd ~
git clone https://github.com/yourname/sentinel.git
cd sentinel
```

Confirm `best.pt` is at the project root:

```bash
ls -la best.pt
```

## Step 2 — Run the installer

From the project root:

```bash
bash backend/deploy/dgx-cloudflare/install.sh
```

This will:
- Install Python dependencies (fastapi, ultralytics, torch, etc.)
- Prompt for your Telegram credentials and create a `.env` file
- Install `cloudflared` (Cloudflare's tunnel client)
- Do a smoke test to confirm the app boots

## Step 3 — Set up Cloudflare Tunnel

**Authenticate:**

```bash
cloudflared tunnel login
```

A browser URL appears in the terminal. Open it on your laptop, log into Cloudflare, and pick the domain you want to use. This downloads a cert to the DGX.

**Create the tunnel:**

```bash
cloudflared tunnel create sentinel
```

Note the tunnel UUID that prints out — you'll need it in the next step.

**Create the tunnel config file** at `~/.cloudflared/config.yml`:

```yaml
tunnel: <PASTE-THE-UUID-HERE>
credentials-file: /home/YOUR_USERNAME/.cloudflared/<UUID>.json

ingress:
  - hostname: sentinel.yourdomain.com
    service: http://localhost:8000
  - service: http_status:404
```

**Route DNS** so `sentinel.yourdomain.com` points at the tunnel:

```bash
cloudflared tunnel route dns sentinel sentinel.yourdomain.com
```

**Test it manually first** to confirm everything works:

```bash
# Terminal 1: start the app
python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000

# Terminal 2: start the tunnel
cloudflared tunnel run sentinel
```

Open `https://sentinel.yourdomain.com` in a browser. You should see the Sentinel UI. 🎉

Press Ctrl+C in both terminals when confirmed.

## Step 4 — Install the systemd services (auto-start on boot)

This is the step that makes the app run forever without you.

**Edit the two service files** in `backend/deploy/dgx-cloudflare/` — replace `YOUR_USERNAME` with your actual Linux username:

```bash
cd ~/sentinel/backend/deploy/dgx-cloudflare

# Replace YOUR_USERNAME in both service files
sed -i "s/YOUR_USERNAME/$(whoami)/g" sentinel.service
sed -i "s/YOUR_USERNAME/$(whoami)/g" cloudflared-sentinel.service
```

**Install them:**

```bash
sudo cp sentinel.service /etc/systemd/system/
sudo cp cloudflared-sentinel.service /etc/systemd/system/
sudo systemctl daemon-reload

# Enable = "start on every boot"
# Now    = "also start right now"
sudo systemctl enable --now sentinel
sudo systemctl enable --now cloudflared-sentinel
```

**Check status:**

```bash
sudo systemctl status sentinel
sudo systemctl status cloudflared-sentinel
```

Both should show `active (running)` in green.

## Step 5 — Confirm it's live

Open `https://sentinel.yourdomain.com` in your browser from anywhere — your phone, a friend's laptop, a coffee shop. It should work. The DGX is now serving the app 24/7.

## Step 6 — Verify Telegram

```bash
curl -X POST https://sentinel.yourdomain.com/api/test-alert
```

You should get a test message in your Telegram chat.

---

## Day-to-day commands

**View app logs:**
```bash
sudo journalctl -u sentinel -f
```

**View tunnel logs:**
```bash
sudo journalctl -u cloudflared-sentinel -f
```

**Restart the app after a code change:**
```bash
cd ~/sentinel
git pull
sudo systemctl restart sentinel
```

**Stop the app temporarily:**
```bash
sudo systemctl stop sentinel
```

**Permanently remove it:**
```bash
sudo systemctl disable --now sentinel cloudflared-sentinel
sudo rm /etc/systemd/system/sentinel.service
sudo rm /etc/systemd/system/cloudflared-sentinel.service
```

---

## Troubleshooting

**Browser shows "connection refused":** Either the app isn't running (`systemctl status sentinel`) or the tunnel isn't (`systemctl status cloudflared-sentinel`). Check logs with `journalctl`.

**Webcam button doesn't work:** Check browser console (F12). Modern browsers require HTTPS for camera access — Cloudflare Tunnel gives you HTTPS automatically, so this should work out of the box.

**GPU not being used:** `curl https://sentinel.yourdomain.com/api/debug` and look at the `device` field. If it says `cpu`, check `/var/log/` for "CUDA requested but not available" warnings. Verify `nvidia-smi` works on the DGX.

**Want to use a specific GPU:** Edit `sentinel.service` and uncomment the `Environment="CUDA_VISIBLE_DEVICES=2"` line (use whatever GPU number you want), then `sudo systemctl daemon-reload && sudo systemctl restart sentinel`.
