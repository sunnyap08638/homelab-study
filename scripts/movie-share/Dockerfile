FROM python:3.12-slim-bookworm
WORKDIR /app
COPY public.py store.py player.html player.js style.css ./
USER 1000:1000
CMD ["python3", "-u", "public.py"]
