FROM debian:trixie-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates python3 tini && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/faerofm
ENTRYPOINT ["/usr/bin/tini", "-g", "--"]

FROM base AS audio
RUN apt-get update && apt-get install -y --no-install-recommends python3-aiohttp python3-mutagen ffmpeg && rm -rf /var/lib/apt/lists/*
RUN ln -s /srv/radio media && mkdir -p config data /var/log/faerofm /var/www/fm.faero.top/site/cache

FROM audio AS engine-deps
RUN apt-get update && apt-get install -y --no-install-recommends python3-venv python3-audioop-lts geoip-bin geoip-database && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv --system-site-packages /venv && /venv/bin/pip install --no-cache-dir --only-binary=:all: 'librosa==0.11.0' 'yt-dlp>=2025.10.14'

FROM audio AS liquidsoap-deps
RUN apt-get update && apt-get install -y --no-install-recommends liquidsoap libjemalloc2 && rm -rf /var/lib/apt/lists/*

FROM base AS icecast-deps
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends icecast2 && rm -rf /var/lib/apt/lists/*

FROM base AS web-deps
RUN apt-get update && apt-get install -y --no-install-recommends php-fpm php-curl php-mbstring php-xml php-gd && rm -rf /var/lib/apt/lists/*

FROM base AS gateway
RUN apt-get update && apt-get install -y --no-install-recommends nginx && rm -rf /var/lib/apt/lists/*
COPY deploy/docker/nginx.conf /etc/nginx/sites-enabled/default
COPY web/public/ /var/www/fm.faero.top/site/
CMD ["nginx", "-g", "daemon off;"]

FROM web-deps AS web
COPY web/public/ /var/www/fm.faero.top/site/
COPY web/app/ /var/www/fm.faero.top/app/
COPY deploy/docker/icecast-credentials.php /etc/fm.faero.top/secrets.php
COPY deploy/docker/fpm.conf /etc/php/8.4/fpm/pool.d/www.conf
RUN mkdir -p /run/php /var/www/fm.faero.top/var /var/log/php-sites && chown www-data /var/log/php-sites /var/www/fm.faero.top/var
CMD ["php-fpm8.4", "-F"]

FROM icecast-deps AS icecast
COPY deploy/docker/worker.py deploy/docker/icecast.xml ./
USER icecast2
CMD ["python3", "worker.py", "icecast2"]

FROM liquidsoap-deps AS liquidsoap
COPY engine/automix.liq engine/automix.liq
COPY deploy/docker/worker.py ./
ENV MALLOC_CONF=narenas:2,dirty_decay_ms:1000,muzzy_decay_ms:1000,background_thread:true OCAMLRUNPARAM=s=2M,o=30
CMD ["python3", "worker.py", "faerofm-engine"]

FROM engine-deps AS engine
COPY engine/ engine/
COPY web/public/files/Cover.png /var/www/fm.faero.top/site/files/Cover.png
ENV FM_CONTAINER=1 OPENBLAS_NUM_THREADS=2 NUMBA_NUM_THREADS=2
CMD ["/venv/bin/python", "engine/server.py"]
