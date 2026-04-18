# DGX Browser-Based Surveillance System

This project is a complete re-architecture of the Tkinter desktop GUI app into a headless, GPU-accelerated web streaming service designed specifically for the DGX server.

## Why this Architecture?
1. **Headless Execution**: The DGX does not run a GUI (X11). Tkinter and OpenCV `imshow()` will fail or be extremely slow over SSH forwarding. This architecture runs completely headless.
2. **GPU Optimization**: Runs YOLOv8 directly on PyTorch CUDA, utilizing DGX high-end GPUs to achieve 30+ FPS.
3. **Universal Access**: Streams annotated video natively to any browser (laptop, phone, tablet) using MJPEG, which is incredibly efficient on LANs and doesn't require complex WebRTC STUN/TURN setups.
4. **Resiliency**: Built on FastAPI and Uvicorn. It doesn't block on Telegram requests, thanks to async execution.

## Setup & Run Instructions

### 1. Installation

Regardless of whether you are on your laptop or the DGX server, setup your dependencies first:

```bash
# Optional: create a virtual environment first
pip install -r requirements.txt
```

*(Note: We use `opencv-python-headless` instead of `opencv-python` so it doesn't crash trying to load Qt GUI libraries on the headless DGX).*

### 2. Configuration

Copy the example environment file:
```bash
cp .env.example .env
```

Edit the `.env` file to match your environment:
- `WEAPON_MODEL_PATH`: Set this to your `best.pt` file path. (e.g., `/home/23uec504/yolo_work/weights/best.pt`)
- `WEAPON_BOT_TOKEN`: Your Telegram Bot API token.
- `WEAPON_CHAT_ID`: Your Telegram Chat ID.
- `WEAPON_SOURCE`: The default video source. 0 = webcam, `file.mp4` = local file, `rtsp://...` = IP camera.

### 3. Running Locally (Your Laptop / CPU)

If you just want to test it out on your laptop using CPU:

```powershell
# Inside the weapon_detection_web folder:
python run.py
```

Then open `http://localhost:8000` in your web browser.

### 4. Running on the DGX Server (GPU 2)

Assuming you are SSH'd into the DGX:

```bash
cd /home/23uec504/yolo_work/weapon_detection_web

# Force PyTorch to only see GPU index 2
export CUDA_VISIBLE_DEVICES=2

# Run the server bound to all IPs
python run.py
```

### 5. Accessing the DGX Server from your Laptop/Phone

If the DGX is on your local network and port 8000 is open, simply type `http://<DGX-IP>:8000` in any browser.

**If the DGX port is blocked by a firewall (common in university/corporate networks):**
You must map the port to your laptop using SSH tunneling.

Open a new terminal on your **laptop** and run:
```bash
ssh -L 8000:localhost:8000 23uec504@<DGX-IP>
```
Leave this terminal open.
Now go to your laptop's browser and visit: `http://localhost:8000`. It will securely tunnel the video feed from the DGX to your laptop.

## How to use the App

1. **Dashboard**: Once you load the page, you'll see the offline dashboard. 
2. **Start Video**: Type your video file path (e.g. `/home/.../knife_test.mp4`) or `0` for webcam into the "Camera Source" box and click **START**.
3. **Live Stats**: Watch the Weapon Detection count, FPS, and Threat level update live.
4. **Live Feed**: The video will stream natively to your browser with all YOLO bounding boxes drawn onto it.

## Where files are saved
- When a threat is detected, an alert is sent via Telegram.
- The snapshot frame used for the alert is also saved locally into the `detection_captures` folder. You can view these via the dashboard's "Detection Log".

## FPS Optimization Details
- **Frame Pacing**: If you feed a 30 FPS video file into the system, the server intentionally slows down the read loop to match 30 FPS. This prevents the video from playing at 200 FPS like a fast-forward movie.
- **Background Tasks**: Telegram alerts involve slow HTTP network calls. They are passed to a background `asyncio` task so the video feed never stutters when an alert triggers.
- **MJPEG Streaming**: MJPEG encodes each frame as a raw JPEG image and streams it. There's no H.264 compression overhead, making it incredibly fast for local network transmission.
- **Object Tracking Deduplication**: The custom `IoUTracker` ensures that if a person holds up a gun for 5 minutes, you only get 1 Telegram alert, not 10,000. It tracks the object boundary frame-by-frame. 
