document.addEventListener('DOMContentLoaded', () => {
    // DOM Elements
    const btnStart = document.getElementById('btn-start');
    const btnStop = document.getElementById('btn-stop');
    const videoFeed = document.getElementById('video-feed');
    const videoPlaceholder = document.getElementById('video-placeholder');
    const confSlider = document.getElementById('conf-slider');
    const confDisplay = document.getElementById('conf-display');
    const sourceInput = document.getElementById('source-input');

    // Upload Elements
    const btnBrowse = document.getElementById('btn-browse');
    const videoUpload = document.getElementById('video-upload');
    const btnUpload = document.getElementById('btn-upload');
    const btnWebcam = document.getElementById('btn-webcam');
    const uploadStatus = document.getElementById('upload-status');
    const uploadAction = document.getElementById('upload-action');
    const uploadFilename = document.getElementById('upload-filename');

    // Status Elements
    const connStatus = document.getElementById('conn-status');
    const connText = document.getElementById('conn-text');
    const connDot = connStatus.querySelector('.dot');
    const fpsCounter = document.getElementById('fps-counter');
    const resolutionPill = document.getElementById('resolution');
    const liveClock = document.getElementById('live-clock');

    // Stats Elements
    const statFrames = document.getElementById('stat-frames');
    const statDetections = document.getElementById('stat-detections');
    const statAlerts = document.getElementById('stat-alerts');
    const statDevice = document.getElementById('stat-device');

    // Threat Elements
    const threatBar = document.getElementById('threat-bar');
    const threatLabel = document.getElementById('threat-label');
    const threatDetail = document.getElementById('threat-detail');

    // Log
    const eventLog = document.getElementById('event-log');
    const logCount = document.getElementById('log-count');

    // Toast
    const toastContainer = document.getElementById('toast-container');

    // State
    let isRunning = false;
    let ws = null;
    let reconnectTimeout = null;

    // ── Toast helper (replaces native alert) ─────────────────────
    function toast(message, type = 'info', duration = 4000) {
        const el = document.createElement('div');
        el.className = `toast ${type}`;
        el.textContent = message;
        toastContainer.appendChild(el);
        setTimeout(() => {
            el.style.opacity = '0';
            el.style.transform = 'translateX(40px)';
            el.style.transition = 'all 0.25s ease';
            setTimeout(() => el.remove(), 260);
        }, duration);
    }

    // ── Live clock ───────────────────────────────────────────────
    function tickClock() {
        const now = new Date();
        const pad = (n) => String(n).padStart(2, '0');
        liveClock.textContent = `${pad(now.getHours())}:${pad(now.getMinutes())}:${pad(now.getSeconds())}`;
    }
    tickClock();
    setInterval(tickClock, 1000);

    // ── API Calls ────────────────────────────────────────────────
    async function fetchStatus() {
        try {
            const res = await fetch('/api/status');
            const data = await res.json();

            isRunning = data.running;
            statDevice.textContent = (data.device || 'cpu').toUpperCase();

            updateUIState();
        } catch (e) {
            console.error('Failed to fetch status:', e);
        }
    }

    async function startDetection() {
        try {
            const source = sourceInput.value.trim();

            if (source === 'browser') {
                await startWebcamCapture();
            }

            const res = await fetch(`/api/start?source=${encodeURIComponent(source)}`, { method: 'POST' });
            if (res.ok) {
                // Refresh cache-busting URL
                videoFeed.src = `/stream?t=${new Date().getTime()}`;
                videoFeed.style.display = 'block';
                videoPlaceholder.style.display = 'none';
                isRunning = true;
                resolutionPill.textContent = 'LIVE';
                updateUIState();
                toast('Detection started', 'success', 2500);
            } else {
                toast('Failed to start camera. Check the source.', 'error');
            }
        } catch (e) {
            console.error('Start failed:', e);
            toast('Could not start detection.', 'error');
        }
    }

    async function stopDetection() {
        try {
            if (typeof stopWebcamCapture === 'function') stopWebcamCapture();
            const res = await fetch('/api/stop', { method: 'POST' });
            if (res.ok) {
                videoFeed.src = '';
                videoFeed.style.display = 'none';
                videoPlaceholder.style.display = 'flex';
                isRunning = false;
                fpsCounter.textContent = 'FPS —';
                resolutionPill.textContent = 'READY';
                setThreat('NO THREAT', 'System monitoring…', 'safe');
                updateUIState();
                toast('Detection stopped', 'info', 2000);
            }
        } catch (e) {
            console.error('Stop failed:', e);
        }
    }

    async function updateConfig() {
        const val = confSlider.value;
        confDisplay.textContent = val;
        try {
            await fetch(`/api/config?conf=${val}`, { method: 'POST' });
        } catch (e) {
            console.error('Config update failed:', e);
        }
    }

    // ── Threat state helper ─────────────────────────────────────
    function setThreat(label, detail, level) {
        threatLabel.textContent = label;
        threatDetail.textContent = detail;
        threatBar.classList.remove('threat-high', 'threat-critical');
        if (level === 'critical') {
            threatBar.classList.add('threat-critical');
            threatLabel.style.color = '#ef4444';
        } else if (level === 'high') {
            threatBar.classList.add('threat-high');
            threatLabel.style.color = '#f59e0b';
        } else {
            threatLabel.style.color = '#10b981';
        }
    }

    // ── Event Listeners ─────────────────────────────────────────
    btnStart.addEventListener('click', startDetection);
    btnStop.addEventListener('click', stopDetection);

    confSlider.addEventListener('input', () => {
        confDisplay.textContent = confSlider.value;
    });
    confSlider.addEventListener('change', updateConfig);

    // ── Webcam capture ──────────────────────────────────────────
    let mediaStream = null;
    let cameraWs = null;
    let captureInterval = null;

    async function startWebcamCapture() {
        try {
            mediaStream = await navigator.mediaDevices.getUserMedia({
                video: { width: 640, height: 480 },
                audio: false
            });
            const hiddenVideo = document.createElement('video');
            hiddenVideo.srcObject = mediaStream;
            hiddenVideo.play();

            const canvas = document.createElement('canvas');
            canvas.width = 640;
            canvas.height = 480;
            const ctx = canvas.getContext('2d');

            const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
            cameraWs = new WebSocket(`${wsProtocol}//${window.location.host}/ws/video_upload`);

            cameraWs.onopen = () => {
                captureInterval = setInterval(() => {
                    if (cameraWs.readyState === WebSocket.OPEN) {
                        ctx.drawImage(hiddenVideo, 0, 0, canvas.width, canvas.height);
                        cameraWs.send(canvas.toDataURL('image/jpeg', 0.7));
                    }
                }, 33); // ~30 fps
            };
        } catch (e) {
            console.error('Webcam error:', e);
            toast('Camera permission denied. Please allow browser access.', 'error');
            stopWebcamCapture();
            throw e;
        }
    }

    function stopWebcamCapture() {
        if (captureInterval) clearInterval(captureInterval);
        if (cameraWs) cameraWs.close();
        if (mediaStream) mediaStream.getTracks().forEach(t => t.stop());
        captureInterval = null;
        cameraWs = null;
        mediaStream = null;
    }

    btnWebcam.addEventListener('click', () => {
        sourceInput.value = 'browser';
        startDetection();
    });

    // ── Upload logic ────────────────────────────────────────────
    btnBrowse.addEventListener('click', () => {
        videoUpload.click();
    });

    videoUpload.addEventListener('change', () => {
        if (videoUpload.files.length > 0) {
            const f = videoUpload.files[0];
            uploadAction.style.display = 'flex';
            uploadFilename.textContent = `📎 ${f.name}  •  ${(f.size / (1024 * 1024)).toFixed(1)} MB`;
            sourceInput.value = 'Selected: ' + f.name;
        } else {
            uploadAction.style.display = 'none';
        }
    });

    btnUpload.addEventListener('click', async () => {
        if (videoUpload.files.length === 0) return;

        btnUpload.disabled = true;
        btnBrowse.disabled = true;
        uploadStatus.style.display = 'flex';

        const formData = new FormData();
        formData.append('file', videoUpload.files[0]);

        try {
            const res = await fetch('/api/upload', { method: 'POST', body: formData });
            const data = await res.json();

            if (res.ok) {
                sourceInput.value = data.file_path;
                uploadStatus.style.display = 'none';
                uploadAction.style.display = 'none';
                btnUpload.disabled = false;
                btnBrowse.disabled = false;
                startDetection(); // Auto-start
            } else {
                toast('Upload failed: ' + (data.error || 'unknown error'), 'error');
                uploadStatus.style.display = 'none';
                btnUpload.disabled = false;
                btnBrowse.disabled = false;
            }
        } catch (e) {
            console.error('Upload error:', e);
            toast('Upload error. Check your connection.', 'error');
            uploadStatus.style.display = 'none';
            btnUpload.disabled = false;
            btnBrowse.disabled = false;
        }
    });

    function updateUIState() {
        btnStart.disabled = isRunning;
        btnStop.disabled = !isRunning;
        if (isRunning && videoFeed.src === '') {
            videoFeed.src = `/stream?t=${new Date().getTime()}`;
            videoFeed.style.display = 'block';
            videoPlaceholder.style.display = 'none';
        }
    }

    function renderLog(events) {
        if (!events) return;
        logCount.textContent = `${events.length} event${events.length === 1 ? '' : 's'}`;
        if (events.length === 0) return;

        eventLog.innerHTML = '';

        events.forEach(ev => {
            const div = document.createElement('div');
            div.className = 'log-entry';

            if (ev.threat && ev.threat.includes('CRITICAL')) div.classList.add('alert-red');
            else if (ev.threat && ev.threat.includes('HIGH')) div.classList.add('alert-orange');
            else div.classList.add('alert-yellow');

            div.innerHTML = `
                <span class="log-time">[${ev.time}]</span>
                <b>${(ev.type || '').toUpperCase()}</b> (${(ev.conf * 100).toFixed(1)}%)
                <a href="/api/captures/${ev.capture}" target="_blank">View</a>
            `;
            eventLog.appendChild(div);
        });
    }

    // ── WebSocket ──────────────────────────────────────────────
    function connectWebSocket() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws`;

        ws = new WebSocket(wsUrl);

        ws.onopen = () => {
            connDot.className = 'dot online';
            connText.textContent = 'LIVE';
            clearTimeout(reconnectTimeout);
        };

        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);

            if (isRunning !== data.running) {
                isRunning = data.running;
                updateUIState();
                if (!isRunning) {
                    videoFeed.style.display = 'none';
                    videoPlaceholder.style.display = 'flex';
                }
            }

            if (isRunning) fpsCounter.textContent = `FPS ${data.fps}`;
            statFrames.textContent = data.frame_count;
            statDetections.textContent = data.total_detections;
            statAlerts.textContent = data.total_alerts;

            if (isRunning) {
                const level = data.threat_level || 'NO THREAT';
                let severity = 'safe';
                if (level.includes('CRITICAL')) severity = 'critical';
                else if (level.includes('HIGH')) severity = 'high';

                const detail = data.current_weapon
                    ? `${data.current_weapon.toUpperCase()} detected (${(data.current_conf * 100).toFixed(1)}%)`
                    : 'System monitoring…';

                setThreat(level, detail, severity);

                if (data.threat_color && !['critical', 'high'].includes(severity)) {
                    threatLabel.style.color = data.threat_color;
                }
            }

            renderLog(data.events);
        };

        ws.onclose = () => {
            connDot.className = 'dot offline';
            connText.textContent = 'CONNECTING…';
            reconnectTimeout = setTimeout(connectWebSocket, 3000);
        };

        ws.onerror = (err) => {
            console.error('WebSocket error:', err);
            ws.close();
        };
    }

    // Init
    fetchStatus();
    connectWebSocket();
});
