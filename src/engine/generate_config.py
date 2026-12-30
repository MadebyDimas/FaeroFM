#!/usr/bin/env python3
"""Generate the private Liquidsoap config for a prepared installation."""
import os
import re
import sys


def valid_source(source_password):
    pattern = r"[A-Za-z0-9]{16,}"
    if os.environ.get("FAEROFM_LEGACY_SOURCE") == "1":
        pattern = r"[A-Za-z0-9_.@-]{14,}"
    return bool(re.fullmatch(pattern, source_password))


def main():
    if not valid_source(os.environ.get("ICECAST_SOURCE_PASS", "")):
        print("ICECAST_SOURCE_PASS does not match the configured format",
              file=sys.stderr)
        return 1
    # Import only after validation; server.py creates its configured directories.
    from server import radio
    radio.generate_radio_liq()
    return 0


if __name__ == "__main__":
    sys.exit(main())
