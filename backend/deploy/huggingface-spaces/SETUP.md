# Hugging Face Spaces — Step-by-Step Setup

**What you'll get:** A public URL like `https://huggingface.co/spaces/yourname/sentinel` that anyone can open. Runs on CPU for free (2-5 FPS webcam), or upgrade to a GPU tier later for 30 FPS.

**Time needed:** ~15 minutes.

---

## Step 1 — Create a Hugging Face account

1. Go to **https://huggingface.co/join** and sign up.
2. Verify your email.

## Step 2 — Create a new Space

1. Click your profile icon (top right) → **"New Space"**.
2. Fill in:
   - **Space name:** `sentinel` (or whatever you like)
   - **License:** MIT
   - **SDK:** **Docker** (important — pick Docker, not Gradio/Streamlit)
   - **Docker template:** Blank
   - **Hardware:** `CPU basic` for free (upgrade later if you want GPU)
   - **Visibility:** Public or Private
3. Click **"Create Space"**.

HF creates an empty Git repo for you at `https://huggingface.co/spaces/yourname/sentinel`.

## Step 3 — Copy the deployment files to your project root

From inside `backend/deploy/huggingface-spaces/`, copy these **three files** to your **project root** (the folder that contains `backend/` and `frontend/`):

```
project_root/
├── backend/
├── frontend/
├── best.pt
├── Dockerfile           ← copy from deploy/huggingface-spaces/
├── requirements.txt     ← copy from deploy/huggingface-spaces/
├── README.md            ← copy from deploy/huggingface-spaces/
└── .dockerignore        ← copy from deploy/huggingface-spaces/
```

**Why the root?** HF Spaces builds from the repo root, so the `Dockerfile` has to be there.

## Step 4 — Push your code to the HF Space

HF will show you the clone command. Run it locally:

```bash
# Clone your empty Space repo (use your username + space name)
git clone https://huggingface.co/spaces/yourname/sentinel hf-sentinel
cd hf-sentinel

# Copy everything from your project into this folder
cp -r /path/to/your/project/* .
cp -r /path/to/your/project/.dockerignore .

# Commit and push
git add .
git commit -m "Initial deploy"
git push
```

**Heads up about `best.pt`:** If your weights file is bigger than 10 MB, you need Git LFS:

```bash
git lfs install
git lfs track "*.pt"
git add .gitattributes best.pt
git commit -m "Track model with LFS"
git push
```

## Step 5 — Add your secrets

1. On your Space page, click **"Settings"** (gear icon).
2. Scroll to **"Repository secrets"**.
3. Click **"New secret"** and add:
   - Name: `WEAPON_BOT_TOKEN`   Value: your Telegram bot token
   - Name: `WEAPON_CHAT_ID`     Value: your Telegram chat ID
4. Click **"Save"**.

Your code already reads these as environment variables via `python-dotenv`, so no code changes needed.

## Step 6 — Watch it build

Go back to your Space's main page. You'll see a **"Building"** status with live logs. The first build takes ~5-10 minutes (it's downloading PyTorch and Ultralytics). When it's done, the status flips to **"Running"** and the app appears in the iframe.

## Step 7 — Test it

1. Click the three-dots menu on the Space → **"Open in new tab"** to see the app full-screen.
2. Press the **Use Laptop Webcam** button, allow browser permissions, and watch detections.
3. Send a test Telegram alert: visit `https://yourname-sentinel.hf.space/api/test-alert` with a POST request (or use Postman / curl).

## Step 8 (optional) — Upgrade to GPU

1. Go to Space Settings → **"Hardware"**.
2. Pick `T4 small` ($0.60/hour) or `A10G small` ($1.05/hour).
3. Click **"Pause Space"** when you're not using it so you don't get billed for idle time.

When you switch to GPU, also change `WEAPON_DEVICE=cuda` in your Space's **Variables** section (different from secrets — these are non-secret env vars).

---

## Troubleshooting

**Build fails with "file too large":** `best.pt` exceeds HF's direct upload limit. Use Git LFS as shown in Step 4.

**Build succeeds but app crashes:** Click the "Logs" tab on your Space. Most common causes:
- `best.pt` not in the repo (add it)
- Out of memory during model load → on free CPU tier, this can happen with very large models. Upgrade to CPU upgrade tier ($0.03/hr, still cheap) for 32 GB RAM.

**Webcam button does nothing:** HF Spaces serves over HTTPS, so browser webcam permission should work. If it doesn't, check browser console for permissions errors. HTTPS is required — you can't use webcam on HTTP.

**Detections don't appear:** Your model's class names probably don't include "knife/gun/rifle/pistol". Visit `https://yourname-sentinel.hf.space/api/debug` to see the actual class names and raw detection output.
