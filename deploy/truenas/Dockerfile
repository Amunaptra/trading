FROM python:3.12-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Europe/Bucharest

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        ca-certificates \
        coreutils \
        curl \
        findutils \
        procps \
        tzdata \
        util-linux \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir \
        aiohttp==3.13.5 \
        duckdb==1.4.3 \
        Flask==3.0.3 \
        gunicorn==22.0.0 \
        httpx==0.28.1 \
        numpy==2.4.3 \
        pandas==2.3.3 \
        psutil==7.2.1 \
        pyarrow==22.0.0 \
        PyYAML==6.0.1 \
        requests==2.31.0 \
        websockets==16.0 \
        Werkzeug==3.1.8

WORKDIR /srv/ai-server/trading

