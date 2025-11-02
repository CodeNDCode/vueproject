# Use official Python 3.11 slim as base
FROM python:3.11-slim

ENV DEBIAN_FRONTEND=noninteractive
WORKDIR /app

# system deps (libs for soundfile, ffmpeg optional for some audio formats)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libsndfile1 \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install
COPY requirements_scann.txt /app/requirements_scann.txt
RUN python -m pip install --upgrade pip
RUN python -m pip install -r /app/requirements_scann.txt

# Create a non-root user (optional but best practice)
RUN useradd -m appuser
USER appuser
ENV HOME=/home/appuser
WORKDIR /home/appuser/app

# By default, container starts nothing; docker-compose will run per-service commands
VOLUME ["/home/appuser/app/data"]
