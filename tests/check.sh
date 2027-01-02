#!/bin/sh
# Run from any directory. The integration suite creates its own temporary state.
set -eu
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="src/engine${PYTHONPATH:+:$PYTHONPATH}"
for file in tests/*.js; do node "$file"; done
find src/web docker -type f -name '*.php' -exec php -l {} + >/dev/null
liquidsoap --check src/engine/test_transitions.liq
docker compose config -q
python3 -m coverage run --source=src/engine,docker -m unittest discover -s tests
python3 -m coverage report --precision=2
