import os
import cv2
import time
import asyncio
import threading
import json
import logging
from collections import Counter
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Response, UploadFile, File
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings, BASE_DIR, OUTPUT_DIR, UPLOAD_DIR
from backend.detector import WeaponDetector
from backend.tracker import IoUTracker
from backend.alerter import TelegramAlerter
from backend.stream_manager import StreamManager

# Setup Logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("main")

# App Setup
app = FastAPI(title="Weapon Detection System")

# Ensure directories
OUTPUT_DIR.mkdir(exist_ok=True)

# Mount static files for frontend
frontend_dir = BASE_DIR / "frontend"
app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

# ═══════════════════════════════════════════════════════════════════════════════
#  GLOBAL STATE
# ═══════════════════════════════════════════════════════════════════════════════

class AppState:
    def __init__(self):
        self.is_running = False
        self.detector = None
        self.alerter = None
        self.tracker = None
        self.stream_mgr = None
        self.current_frame = None
        self.annotated_frame = None

        # Stats
        self.frame_count = 0
        self.fps = 0.0
        self.total_detections = 0
        self.total_alerts = 0

        # Threat history
        self.detection_window = []  # multi-frame voting
        self.consecutive_count = 0
        self.events_log = []

        # Alert memory — which tracker IDs we've already notified for.
        # Without this, the old logic only saw `is_new=True` on the FIRST
        # frame of a track, but `REQUIRED_CONSECUTIVE` forced us to wait
        # 3 frames — so alerts literally never fired.
        self.alerted_track_ids = set()

        # Track consecutive hit count *per track id* for robust voting.
        self.track_hit_counts = {}

        # Connected clients
        self.ws_clients = set()

state = AppState()

# Initialize modules
state.detector = WeaponDetector()
state.alerter = TelegramAlerter()
state.tracker = IoUTracker(iou_threshold=settings.IOU_TRACKER_THRESHOLD)
state.stream_mgr = StreamManager(settings.DEFAULT_SOURCE)

# ═══════════════════════════════════════════════════════════════════════════════
#  BACKGROUND DETECTION PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

def _process_loop(loop):
    """Main background thread for processing frames and detections."""
    logger.info("Detection loop started")
    fps_start = time.time()
    fps_frames = 0
    blank_frame = np.zeros((720, 1280, 3), dtype=np.uint8) if 'np' in globals() else None

    # We need to import numpy locally if it wasn't done above
    import numpy as np

    while state.is_running:
        ret, frame = state.stream_mgr.read()
        
        if not ret or frame is None:
            time.sleep(0.01)
            continue
            
        state.current_frame = frame.copy()
        state.frame_count += 1
        fps_frames += 1
        
        now = time.time()
        if now - fps_start >= 1.0:
            state.fps = fps_frames / (now - fps_start)
            fps_frames = 0
            fps_start = now
            
        # 1. Inference
        detections = state.detector.predict(frame, min_conf=settings.DEFAULT_CONF_THRESHOLD)
        
        # 2. Tracking (Deduplication)
        tracked_detections = state.tracker.update(detections)
        if tracked_detections:
            state.total_detections += 1
        
        # 3. Annotation
        state.annotated_frame = state.detector.annotate(
            frame, tracked_detections, fps=state.fps
        )
        
        # 4. Threat evaluation & Alerts
        if tracked_detections:
            # Sliding window for UI threat-level display
            best = max(tracked_detections, key=lambda d: d["conf"])
            state.consecutive_count += 1
            state.detection_window.append(best)
            if len(state.detection_window) > settings.REQUIRED_CONSECUTIVE:
                state.detection_window = state.detection_window[-settings.REQUIRED_CONSECUTIVE:]

            # Per-track consecutive-hit counting (the real alert gate).
            # A track needs to survive REQUIRED_CONSECUTIVE frames before we
            # alert on it. This replaces the broken has_new_object check,
            # which could never be True at the same time as consecutive_count>=3.
            current_ids = set()
            for det in tracked_detections:
                tid = det.get("track_id")
                if tid is None:
                    continue
                current_ids.add(tid)
                state.track_hit_counts[tid] = state.track_hit_counts.get(tid, 0) + 1

                # Fire once this track is confirmed and hasn't been alerted yet.
                if (state.track_hit_counts[tid] >= settings.REQUIRED_CONSECUTIVE
                        and tid not in state.alerted_track_ids):
                    state.alerted_track_ids.add(tid)

                    voted_type = det["type"]
                    best_conf = det["conf"]
                    threat_text, _ = settings.get_threat_level(voted_type, best_conf)

                    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                    capture_filename = f"alert_{ts}_{voted_type}.jpg"
                    capture_path = OUTPUT_DIR / capture_filename
                    cv2.imwrite(str(capture_path), state.annotated_frame)

                    event = {
                        "time": datetime.now().strftime("%H:%M:%S"),
                        "type": voted_type,
                        "conf": best_conf,
                        "threat": threat_text,
                        "capture": capture_filename
                    }
                    state.events_log.insert(0, event)
                    if len(state.events_log) > 50:
                        state.events_log.pop()

                    # Dispatch async telegram alert onto the main event loop
                    asyncio.run_coroutine_threadsafe(
                        state.alerter.send_alert(
                            voted_type, best_conf, capture_path,
                            settings.CAMERA_NAME, threat_text
                        ),
                        loop
                    )
                    state.total_alerts += 1
                    logger.info(f"🚨 New threat confirmed: track#{tid} "
                                f"{voted_type} ({best_conf:.1%}) — "
                                f"alert dispatched to Telegram")

            # GC: drop hit counts for tracks that are no longer visible
            for tid in list(state.track_hit_counts.keys()):
                if tid not in current_ids:
                    state.track_hit_counts.pop(tid, None)
        else:
            state.consecutive_count = 0
            state.detection_window.clear()
            # Don't clear alerted_track_ids — the tracker's own max_lost
            # will eventually remove the track. If the same weapon leaves
            # frame and a *new* track id is created, that one can alert.
            
        time.sleep(0.001) # Yield a tiny amount of time to push websockets
        
    logger.info("Detection loop exiting.")

# ═══════════════════════════════════════════════════════════════════════════════
#  ROUTES
# ═══════════════════════════════════════════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
async def get_index():
    with open(frontend_dir / "index.html", "r", encoding="utf-8") as f:
        return f.read()

@app.on_event("startup")
async def startup_event():
    logger.info("System Startup Completed.")
    
@app.on_event("shutdown")
async def shutdown_event():
    state.is_running = False
    if state.stream_mgr:
        state.stream_mgr.stop()

# --- MJPEG Streaming Endpoint ---
async def mjpeg_generator():
    black_frame = np.zeros((480, 640, 3), dtype=np.uint8) if 'np' in globals() else None
    
    while True:
        if not state.is_running or state.annotated_frame is None:
            # Yield a holding frame or sleep
            await asyncio.sleep(0.1)
            continue
            
        # Encode as JPEG
        ret, buffer = cv2.imencode('.jpg', state.annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ret:
            continue
            
        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n'
        )
        await asyncio.sleep(1/30.0) # approx 30fps max push rate

@app.get("/stream")
async def get_video_stream():
    import numpy as np
    return StreamingResponse(
        mjpeg_generator(), 
        media_type="multipart/x-mixed-replace; boundary=frame"
    )

# --- WebSocket for Real-time Stats ---
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    state.ws_clients.add(websocket)
    try:
        while True:
            # Compute current threat
            current_threat = "NO THREAT"
            current_threat_color = "#00CC44"
            current_weapon = ""
            current_conf = 0.0
            
            if state.detection_window:
                last = state.detection_window[-1]
                current_weapon = last["type"]
                current_conf = last["conf"]
                current_threat, current_threat_color = settings.get_threat_level(current_weapon, current_conf)
                
            payload = {
                "running": state.is_running,
                "fps": round(state.fps, 1),
                "frame_count": state.frame_count,
                "total_detections": state.total_detections,
                "total_alerts": state.total_alerts,
                "threat_level": current_threat,
                "threat_color": current_threat_color,
                "current_weapon": current_weapon,
                "current_conf": round(current_conf, 2),
                "events": state.events_log[:5] # Send only last 5 for live ticker
            }
            await websocket.send_json(payload)
            await asyncio.sleep(0.5) # Send updates every 500ms
    except WebSocketDisconnect:
        state.ws_clients.remove(websocket)

@app.websocket("/ws/video_upload")
async def websocket_video_upload(websocket: WebSocket):
    await websocket.accept()
    logger.info("Browser camera WebSocket connected.")
    import base64
    import numpy as np
    try:
        while True:
            data = await websocket.receive_text()
            if not state.is_running or not state.stream_mgr.is_browser:
                continue
                
            if "," in data:
                b64_data = data.split(",")[1]
            else:
                b64_data = data
                
            img_bytes = base64.b64decode(b64_data)
            np_arr = np.frombuffer(img_bytes, np.uint8)
            frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            
            if frame is not None:
                state.stream_mgr.push_frame(frame)
    except WebSocketDisconnect:
        logger.info("Browser camera WebSocket disconnected.")
    except Exception as e:
        logger.error(f"Error in video upload websocket: {e}")

# --- API Endpoints ---
@app.post("/api/start")
async def api_start(source: str = None):
    if state.is_running:
        return {"status": "already running"}
        
    if source:
        state.stream_mgr.set_source(source)
        
    started = state.stream_mgr.start()
    if not started:
        return JSONResponse(status_code=400, content={"error": "Could not open video source"})
        
    state.is_running = True
    state.frame_count = 0
    state.fps = 0.0
    state.total_detections = 0
    state.consecutive_count = 0
    state.detection_window.clear()
    state.alerted_track_ids.clear()
    state.track_hit_counts.clear()
    state.tracker = IoUTracker(iou_threshold=settings.IOU_TRACKER_THRESHOLD)  # Reset tracker
    
    # Start thread
    loop = asyncio.get_running_loop()
    threading.Thread(target=_process_loop, args=(loop,), daemon=True).start()
    
    return {"status": "started", "source": state.stream_mgr.source}

@app.post("/api/stop")
async def api_stop():
    state.is_running = False
    state.stream_mgr.stop()
    return {"status": "stopped"}

@app.post("/api/upload")
async def api_upload(file: UploadFile = File(...)):
    import shutil
    try:
        # Save file to the uploads directory
        file_path = UPLOAD_DIR / file.filename
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Return the absolute path as string so the frontend can set it as source
        return {"status": "success", "file_path": str(file_path)}
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        return JSONResponse(status_code=500, content={"error": "File upload failed"})

@app.get("/api/status")
async def get_status():
    return {
        "running": state.is_running,
        "device": state.detector.device,
        "model": str(state.detector.model_path),
        "source": state.stream_mgr.source,
        "classes": state.detector.names
    }
    
@app.post("/api/config")
async def update_config(conf: float = None):
    if conf is not None:
        settings.DEFAULT_CONF_THRESHOLD = conf
    return {"status": "updated", "conf": settings.DEFAULT_CONF_THRESHOLD}

@app.get("/api/events")
async def get_events():
    return {"events": state.events_log}

@app.get("/api/captures/{filename}")
async def get_capture(filename: str):
    file_path = OUTPUT_DIR / filename
    if not file_path.exists():
        return JSONResponse(status_code=404, content={"error": "File not found"})
    return FileResponse(file_path)


@app.post("/api/test-alert")
async def api_test_alert():
    """
    Probe the Telegram bot: verifies the token, confirms the chat, and
    sends a test message. Surfaces the exact error if something is wrong.
    """
    result = await state.alerter.test_connection()
    status = 200 if result.get("ok") else 400
    return JSONResponse(status_code=status, content=result)


@app.get("/api/debug")
async def api_debug():
    """
    Dump the current live state: model path, class map, thresholds,
    and the raw output of the last detector run. Useful to see *why*
    your test image isn't being flagged.
    """
    import numpy as np
    info = {
        "model_path": state.detector.model_path,
        "model_loaded": state.detector.model is not None,
        "classes": state.detector.names,
        "device": state.detector.device,
        "default_conf": settings.DEFAULT_CONF_THRESHOLD,
        "class_conf": settings.CLASS_CONF,
        "telegram_enabled": state.alerter.enabled,
        "running": state.is_running,
        "total_alerts": state.total_alerts,
        "alerted_track_ids": list(state.alerted_track_ids),
        "active_tracks": list(state.track_hit_counts.items()),
    }
    if state.current_frame is not None:
        _, raw = state.detector.predict(
            state.current_frame,
            min_conf=0.05,  # dump everything the model sees
            debug=True,
        )
        info["last_raw_detections"] = raw
    return info


@app.post("/api/test-image")
async def api_test_image(file: UploadFile = File(...)):
    """
    Run detection on a single uploaded still image. Returns the raw
    detections so you can confirm the model actually sees your weapons.
    """
    import numpy as np
    contents = await file.read()
    arr = np.frombuffer(contents, np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        return JSONResponse(status_code=400, content={"error": "Not a valid image"})

    filtered, raw = state.detector.predict(frame, min_conf=0.05, debug=True)
    return {
        "filename": file.filename,
        "shape": list(frame.shape),
        "raw_detections": raw,                  # everything the model output
        "filtered_detections": [                 # what survived thresholds
            {"type": d["type"], "raw": d["raw"], "conf": round(d["conf"], 3), "box": list(d["box"])}
            for d in filtered
        ],
    }


if __name__ == "__main__":
    import uvicorn
    # Host/port configurable via env for platform portability
    # (HF Spaces = 7860, Render = 10000, DGX = 8000, etc.)
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("backend.main:app", host=host, port=port, reload=False)
