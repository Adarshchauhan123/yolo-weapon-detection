# Render or Railway — Step-by-Step Setup

**What you'll get:** A hosted URL on a real PaaS. CPU only (2-5 FPS webcam). Proper dashboards, logs, and custom domain support.

**Time needed:** ~15 minutes.

---

## Option A: Render.com (recommended)

### Step 1 — Copy deployment files to project root

From `backend/deploy/render-railway/`, copy these two files to your project root:
- `render.yaml`
- `requirements.txt`

### Step 2 — Push to GitHub

```bash
git add render.yaml requirements.txt
git commit -m "Add Render deployment config"
git push
```

### Step 3 — Create the service

1. Sign in at **https://render.com** with your GitHub account.
2. Click **"New +"** → **"Blueprint"**.
3. Connect your GitHub repo. Render reads `render.yaml` automatically.
4. Click **"Apply"**.

### Step 4 — Add secrets

In the Render dashboard, on your service's page:

1. Go to **"Environment"** tab.
2. Find `WEAPON_BOT_TOKEN` and `WEAPON_CHAT_ID` (they're listed but empty because of `sync: false`).
3. Click each, paste your Telegram values, **"Save Changes"**.

The service rebuilds automatically.

### Step 5 — Handle the best.pt model file

Render's free tier has a 512 MB build cache. If `best.pt` is larger than ~50 MB or you want faster builds, do one of:

**Option 1 — Git LFS** (if already using it):
```bash
git lfs track "*.pt"
git push
```

**Option 2 — Download at startup** (cleaner for large models):

Add this to `backend/main.py` just before the detector is initialized:

```python
import urllib.request
from pathlib import Path
MODEL_URL = os.getenv("WEAPON_MODEL_URL")
if MODEL_URL and not Path(settings.MODEL_PATH).exists():
    logger.info(f"Downloading model from {MODEL_URL}")
    urllib.request.urlretrieve(MODEL_URL, settings.MODEL_PATH)
```

Then host `best.pt` on Hugging Face / Google Drive / S3 and set `WEAPON_MODEL_URL` as a secret.

### Step 6 — Test

Open your Render URL (shown on the dashboard, something like `https://sentinel.onrender.com`), allow webcam, and test. Send a test Telegram alert:

```bash
curl -X POST https://sentinel.onrender.com/api/test-alert
```

---

## Option B: Railway.app

### Step 1 — Copy deployment files

From `backend/deploy/render-railway/`, copy these to your project root:
- `railway.json`
- `Procfile`
- `requirements.txt`

### Step 2 — Push to GitHub

```bash
git add railway.json Procfile requirements.txt
git commit -m "Add Railway deployment config"
git push
```

### Step 3 — Create the service

1. Sign in at **https://railway.app**.
2. Click **"New Project"** → **"Deploy from GitHub repo"**.
3. Pick your repo.

Railway detects Python, installs dependencies from `requirements.txt`, and runs the command from `Procfile`.

### Step 4 — Add secrets

In the Railway dashboard:

1. Click your service → **"Variables"** tab.
2. Add:
   - `WEAPON_BOT_TOKEN` = your bot token
   - `WEAPON_CHAT_ID` = your chat ID
   - `WEAPON_DEVICE` = `cpu`

### Step 5 — Enable public URL

1. Service → **"Settings"** → **"Networking"** → **"Generate domain"**.
2. You get a URL like `sentinel.up.railway.app`.

### Step 6 — Test

Same as Render — open the URL, test webcam, test Telegram.

---

## Which platform should you pick?

**Render** if you want:
- A free tier (with auto-sleep after 15 min inactivity)
- A simple "push to deploy" setup with blueprint files in Git

**Railway** if you want:
- Cleanest UI / best developer experience
- $5/month credit covers a small always-on service
- No auto-sleep

Both have the same CPU performance limits — 2-5 FPS for webcam detection.

---

## Troubleshooting

**"Out of memory" during build:** Your `torch` package is too large. Make sure `requirements.txt` uses the CPU-only index (the `--extra-index-url https://download.pytorch.org/whl/cpu` line).

**App crashes on startup with "model not found":** `best.pt` isn't in the repo. Either commit it with Git LFS or use the download-at-startup approach from Step 5.

**Webcam doesn't work:** Both Render and Railway serve HTTPS by default, so browser webcam permissions should work. Check the browser's site permissions if not.

**Render app is slow to respond after idle:** On the free tier, services sleep after 15 min of no traffic. First request after that takes ~30 seconds to wake up. Upgrade to `starter` plan ($7/mo) to prevent auto-sleep.
