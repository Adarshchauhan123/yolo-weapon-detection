# ═══════════════════════════════════════════════════════════════════════
#  Sentinel — Hugging Face Spaces Dockerfile
#  Works on both CPU (free) and GPU (paid T4/A10G) tiers.
# ═══════════════════════════════════════════════════════════════════════

FROM python:3.10-slim

# System packages for OpenCV and video handling
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1-mesa-glx \
        libglib2.0-0 \
        libsm6 libxext6 libxrender1 \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# HF Spaces expects a non-root user with UID 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /home/user/app

# Install deps first for better Docker layer caching
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# Copy application code
COPY --chown=user . .

# HF Spaces requires the app to listen on port 7860
ENV PORT=7860 \
    HOST=0.0.0.0 \
    WEAPON_DEVICE=cpu

EXPOSE 7860

# Launch with uvicorn
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860"]
