# Sentinel — Deployment Roadmap

This folder holds three complete deployment recipes. Pick the one that matches your situation and follow its `SETUP.md`. The app code itself does **not** change between recipes — it auto-detects CPU vs GPU at runtime. Only the platform-specific config files differ.

## Which one should I use?

```
┌─────────────────────────────────────────────────────────────────────┐
│                         QUICK DECISION                              │
├─────────────────────────────────────────────────────────────────────┤
│ I have a DGX with GPU and want a public URL  → dgx-cloudflare       │
│ I want zero cost, free cloud, CPU is fine    → huggingface-spaces   │
│ I want a paid GPU in the cloud, one-click    → huggingface-spaces   │
│ I want a traditional PaaS (GitHub → deploy)  → render-railway       │
└─────────────────────────────────────────────────────────────────────┘
```

## At-a-glance comparison

| Recipe                | GPU?        | Cost           | Public URL  | Difficulty |
|-----------------------|-------------|----------------|-------------|------------|
| dgx-cloudflare        | Yes (yours) | Free           | Yes         | Medium     |
| huggingface-spaces    | CPU free / GPU paid | $0 / $40-50/mo | Yes  | Easy       |
| render-railway        | CPU only    | Free / $7+/mo  | Yes         | Easy       |

## How the three recipes differ

**dgx-cloudflare** — The app keeps running on your DGX, a Cloudflare Tunnel exposes it to the internet as `https://sentinel.yourdomain.com`. You get full GPU speed (30+ FPS). The DGX must be online for the app to be reachable, but with the provided systemd services it auto-starts on boot, so you never have to manually launch anything again.

**huggingface-spaces** — Push your code to a Hugging Face "Space" and it builds + deploys automatically via Docker. Free tier gives 16 GB RAM + 2 CPU cores (~2-5 FPS webcam on CPU). You can upgrade to a T4 GPU for ~$0.60/hour when you need speed, and pause when idle. No DGX needed.

**render-railway** — Traditional cloud platform deploy. Push to GitHub, platform auto-builds. CPU only. Best if you want proper web-hosting with dashboards, logs, custom domains out of the box.

## Before starting any recipe

1. Make sure your trained weights file is named **`best.pt`** and sits at the project root (same level as `backend/` and `frontend/`).
2. Have your Telegram credentials ready: bot token from `@BotFather` and your chat ID.
3. Commit your project to a Git repo (GitHub is easiest for all recipes).

## File layout reference

```
project_root/
├── backend/
├── frontend/
├── best.pt                   ← your weights
├── .env                      ← your secrets (don't commit!)
└── backend/deploy/
    ├── README.md             ← this file
    ├── huggingface-spaces/
    │   ├── SETUP.md          ← step-by-step
    │   ├── Dockerfile
    │   ├── requirements.txt
    │   └── README.md         ← goes IN the HF Space repo
    ├── dgx-cloudflare/
    │   ├── SETUP.md
    │   ├── install.sh
    │   ├── sentinel.service
    │   └── cloudflared-sentinel.service
    └── render-railway/
        ├── SETUP.md
        ├── render.yaml
        ├── railway.json
        ├── Procfile
        └── requirements.txt
```
