# One image for every Python service. Compose chooses which one to run.
FROM python:3.14-slim

# XGBoost needs OpenMP, which the slim image leaves out.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY . /app

# Code stays in /app. Programs run in /work, a volume, so the tables and models
# they create are kept there and never mixed with files on your computer.
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1 HOME=/tmp GIT_PYTHON_REFRESH=quiet
RUN useradd --no-create-home fraud && mkdir -p /work/data/raw && chown -R fraud /work
USER fraud
WORKDIR /work
