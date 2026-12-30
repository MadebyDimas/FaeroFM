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

FROM engine-deps AS station-deps
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    nginx php-fpm php-curl php-xml php-mbstring php-gd icecast2 liquidsoap libjemalloc2 \
    xz-utils curl apache2-utils && rm -rf /var/lib/apt/lists/*
ARG S6_VERSION=3.2.3.2
RUN set -eu; case "$(dpkg --print-architecture)" in \
      amd64) arch=x86_64; hash=e6befcc96a437a3831386ecfc51808c5d3e939dc5fe3c02ae9284599e8aa2408 ;; \
      arm64) arch=aarch64; hash=b17f17a82e7a515c682a91edaf2ffdabb73f891981b6c1fd712115693a2f8b4c ;; \
      *) exit 1 ;; esac; \
    base=https://github.com/just-containers/s6-overlay/releases/download/v$S6_VERSION; \
    curl -fsSL --retry 3 "$base/s6-overlay-noarch.tar.xz" -o /tmp/noarch.xz; \
    curl -fsSL --retry 3 "$base/s6-overlay-$arch.tar.xz" -o /tmp/arch.xz; \
    echo "5379750ed30a84bbd2e2dd74847ba6b5bd29cd0b2e3ea2ec58049b57eb2eda12  /tmp/noarch.xz" | sha256sum -c -; \
    echo "$hash  /tmp/arch.xz" | sha256sum -c -; \
    tar -C / -Jxpf /tmp/noarch.xz && tar -C / -Jxpf /tmp/arch.xz && rm /tmp/noarch.xz /tmp/arch.xz

FROM station-deps AS station
ENV FM_CONTAINER=1 OPENBLAS_NUM_THREADS=2 NUMBA_NUM_THREADS=2 S6_BEHAVIOUR_IF_STAGE2_FAILS=2
COPY web/public/ /var/www/fm.faero.top/site/
COPY web/app/ /var/www/fm.faero.top/app/
COPY engine/ engine/
COPY deploy/docker/icecast-credentials.php /etc/fm.faero.top/secrets.php
COPY deploy/docker/fpm.conf /etc/php/8.4/fpm/pool.d/www.conf
COPY deploy/docker/nginx.conf /etc/nginx/sites-enabled/default
COPY deploy/docker/worker.py deploy/docker/icecast.xml deploy/docker/station.py ./
COPY deploy/docker/services/ /etc/services.d/
COPY deploy/docker/prepare /etc/cont-init.d/10-station
RUN mkdir -p /var/log/php-sites /var/www/fm.faero.top/var /control && \
    chown www-data /var/log/php-sites && chmod +x /etc/services.d/*/run /etc/cont-init.d/10-station
EXPOSE 8080 7493
HEALTHCHECK --interval=20s --timeout=8s --start-period=60s --start-interval=3s --retries=4 CMD ["python3","/opt/faerofm/station.py","check"]
ENTRYPOINT ["/init"]
