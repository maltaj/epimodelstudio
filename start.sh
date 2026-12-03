#!/bin/sh
# Starts the Epidemic Model Studio (Mac and Linux). Run: ./start.sh
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  exec python3 start.py "$@"
fi
echo "Python 3 was not found. Install Python 3.11 or newer from https://www.python.org/downloads/ and run this again."
exit 1
