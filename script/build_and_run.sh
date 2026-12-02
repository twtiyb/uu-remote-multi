#!/usr/bin/env bash
set -euo pipefail
TASK_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="${1:-run}"
case "$MODE" in
  run|--verify|--debug|--logs|--telemetry) ;;
  *) echo "usage: $0 [--verify|--debug|--logs|--telemetry]" >&2; exit 2 ;;
esac

APP_BUNDLE="${UU_MULTI_OUTPUT:-$TASK_ROOT/outputs/UU Remote Account 2.app}"
python3 - "$TASK_ROOT" "$APP_BUNDLE" <<'PY'
import os
import signal
import sys
import time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import uu_remote_multi as tool

app = Path(sys.argv[2]).expanduser().resolve()
if app.exists():
    tool.validate_source('/Applications/UURemote.app')
    tool.generated_copy(app)
    for pid in tool.process_ids(app, include_updater=True):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 5
    while tool.process_ids(app, include_updater=True):
        if time.monotonic() >= deadline:
            raise SystemExit('Quit UU Remote Account 2 before rebuilding it')
        time.sleep(0.1)
PY

python3 "$TASK_ROOT/uu_remote_multi.py" --output "$APP_BUNDLE" --replace
case "$MODE" in
  --debug) exec lldb -- "$APP_BUNDLE/Contents/MacOS/UURemote" ;;
  --logs|--telemetry)
    open -n "$APP_BUNDLE"
    exec /usr/bin/log stream --info --style compact --predicate 'subsystem BEGINSWITH "com.netease.uualt002"'
    ;;
  *) open -n "$APP_BUNDLE" ;;
esac
if [[ "$MODE" == "--verify" ]]; then
  python3 - "$APP_BUNDLE" <<'PY'
import subprocess, sys, time
from pathlib import Path
expected = str(Path(sys.argv[1]).expanduser().resolve() / 'Contents/MacOS/UURemote')
for _ in range(30):
    rows = subprocess.check_output(['ps','-axo','pid,comm'],text=True).splitlines()
    if any(row.strip().split(None,1)[-1] == expected for row in rows):
        print('Generated second instance is running')
        break
    time.sleep(.1)
else:
    raise SystemExit('Second instance did not stay running')
PY
fi
