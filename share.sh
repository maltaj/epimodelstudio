#!/bin/sh
# Same as start.sh, and lets other devices on the same Wi-Fi open it.
cd "$(dirname "$0")" || exit 1
exec ./start.sh --share "$@"
