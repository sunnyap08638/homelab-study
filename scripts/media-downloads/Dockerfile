FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends clamav ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY gate.py /app/gate.py
USER 1000:1000
ENTRYPOINT ["python3", "-u", "/app/gate.py"]
