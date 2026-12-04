#!/usr/bin/env bash
set -eu
scratch_path=$(mktemp -d)
app_pid=
cleanup() {
  if [ -n "$app_pid" ]; then kill "$app_pid" 2>/dev/null || true; wait "$app_pid" 2>/dev/null || true; fi
  rm -r "$scratch_path"
}
trap cleanup EXIT
py=${AEAN_REVIEW_PYTHON:-python}
if "$py" scripts/serve_cockpit.py --host 0.0.0.0 --port 18765 --ventures "$scratch_path/ventures" --private "$scratch_path/private"; then
  exit 1
fi
"$py" scripts/serve_cockpit.py --port 18765 --ventures "$scratch_path/ventures" --private "$scratch_path/private" > "$scratch_path/server.log" 2>&1 &
app_pid=$!
for attempt in {1..30}; do
  if curl -fsS --noproxy '*' -o /dev/null -w 'HTTP %{http_code} redirect %{redirect_url}\n' http://127.0.0.1:18765/; then exit 0; fi
  if ! kill -0 "$app_pid" 2>/dev/null; then break; fi
  sleep 0.2
done
cat "$scratch_path/server.log"
exit 1
