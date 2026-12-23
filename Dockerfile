FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STUDIO_DATA_DIR=/var/data

# FFmpeg and FFprobe are needed to build the videos. Linux does not use youtube/bin.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 10000

# Render sets PORT. Bind to all interfaces inside the container.
CMD ["sh", "-c", "exec python server.py --host 0.0.0.0 --port ${PORT:-8765}"]
