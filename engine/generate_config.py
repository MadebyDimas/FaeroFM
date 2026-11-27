#!/usr/bin/env python3
"""Generate the private Liquidsoap config for a prepared installation."""
import os
import re
import sys


def main():
    source_password = os.environ.get("ICECAST_SOURCE_PASS", "")
    if not re.fullmatch(r"[A-Za-z0-9]{16,}", source_password):
        print("ICECAST_SOURCE_PASS must be at least 16 ASCII letters/digits",
              file=sys.stderr)
        return 1
    # Import only after validation; server.py creates its configured directories.
    from server import radio
    radio.generate_radio_liq()
    return 0


if __name__ == "__main__":
    sys.exit(main())
