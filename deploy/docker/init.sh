#!/bin/sh
# Optional convenience for existing installations; the container bootstraps itself.
set -eu
cd "$(dirname "$0")/../.."
if [ ! -e .env ]; then (umask 077; set -C; cat .env.example > .env); fi
mkdir -p storage/media/Music storage/media/Jingles storage/media/Podcasts
mkdir -p storage/branding
