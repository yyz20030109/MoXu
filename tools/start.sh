#!/bin/sh
# Invoked by the source launchers. No activation, shell profiles, or global pip.
set -eu
root=$(CDPATH= cd -P -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
dev="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
if [ ! -d .deps ]; then dev=; fi
for py in "$root/.venv/bin/python" "$dev" python3.12 /opt/homebrew/bin/python3.12 \
          /usr/local/bin/python3.12 /Library/Frameworks/Python.framework/Versions/3.12/bin/python3.12 python3
do
    if [ -n "$py" ] && "$py" -I -B -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null; then
        exec "$py" -I -B -X utf8 tools/launch.py "$@"
    fi
done
printf '%s\n' '请先安装 Python 3.12。详见 docs/INSTALL.md。' 'Please install Python 3.12 and venv.' >&2
exit 1
