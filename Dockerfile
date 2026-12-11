FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home lifed
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lifed ./lifed
RUN mkdir -p /app/data && chown lifed /app/data
USER lifed
ENV LIFED_DATABASE_URL=sqlite:////app/data/lifed.db LIFED_MEDIA_DIR=/app/data/media
VOLUME /app/data
EXPOSE 8000
CMD ["uvicorn", "lifed.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
