#!/bin/sh
cd "$(dirname "$0")" || exit 1
exec /bin/sh tools/start.sh "$@"
