FROM python:3.12-slim
# ffmpeg strips location and device details from videos
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home lifed
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lifed ./lifed
RUN mkdir -p /app/data && chown lifed /app/data
USER lifed
# Local default: SQLite and a media folder in /app/data. On Render, Supabase settings replace both.
ENV LIFED_DATABASE_URL=sqlite:////app/data/lifed.db LIFED_MEDIA_DIR=/app/data/media
EXPOSE 8000
# Render passes the port in $PORT and sits in front as an https proxy.
CMD uvicorn lifed.app:create_app --factory --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips="*"
