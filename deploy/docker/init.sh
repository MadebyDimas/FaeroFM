#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
if [ ! -e .env ]; then
    (umask 077; set -C; sed "s/^ICECAST_SOURCE_PASS=.*/ICECAST_SOURCE_PASS=$(openssl rand -hex 24)/;s/^ICECAST_ADMIN_PASS=.*/ICECAST_ADMIN_PASS=$(openssl rand -hex 24)/" .env.example > .env)
fi
mkdir -p storage/media/Music storage/media/Jingles storage/media/Podcasts storage/media/Automix storage/data storage/config storage/cache/covers storage/cache/tracks storage/var
chmod 700 storage/config storage/data
chown 33:33 storage/cache storage/cache/covers storage/cache/tracks storage/var
