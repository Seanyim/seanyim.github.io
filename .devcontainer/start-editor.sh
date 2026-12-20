#!/usr/bin/env bash
set -euo pipefail

backend=http://127.0.0.1:8000/admin
if curl --fail --silent --output /dev/null "$backend"; then
    exit 0
fi

nohup .venv/bin/python app.py </dev/null >/tmp/homepage-editor.log 2>&1 &
server=$!
for attempt in {1..50}; do
    if curl --fail --silent --output /dev/null "$backend"; then
        exit 0
    fi
    if ! kill -0 "$server" 2>/dev/null; then
        break
    fi
    sleep 0.2
done
cat /tmp/homepage-editor.log >&2
exit 1
