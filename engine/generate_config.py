#!/usr/bin/env python3
"""Generate the private Liquidsoap config for a prepared installation."""
import os
import re
import sys


def main():
    source_password = os.environ.get("ICECAST_SOURCE_PASS", "")
    pattern = r"[A-Za-z0-9]{16,}"
    if os.environ.get("FAEROFM_LEGACY_SOURCE") == "1":
        pattern = r"[A-Za-z0-9_.@-]{14,}"
    if not re.fullmatch(pattern, source_password):
        print("ICECAST_SOURCE_PASS does not match the configured format",
              file=sys.stderr)
        return 1
    # Import only after validation; server.py creates its configured directories.
    from server import radio
    radio.generate_radio_liq()
    return 0


if __name__ == "__main__":
    sys.exit(main())
