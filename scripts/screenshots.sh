#!/usr/bin/env bash
# Regenerate README screenshots from a running CivicPulse (default: Vite dev server).
#   BASE=http://localhost:8080 ./scripts/screenshots.sh
set -euo pipefail
BASE="${BASE:-http://localhost:5173}"
OUT="$(cd "$(dirname "$0")/.." && pwd)/docs/screenshots"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
mkdir -p "$OUT"
shot() { # name url width height
  local profile; profile="$(mktemp -d)"
  "$CHROME" --headless=new --disable-gpu --use-angle=swiftshader --enable-unsafe-swiftshader --hide-scrollbars \
    --user-data-dir="$profile" --window-size="$3,$4" --virtual-time-budget=15000 --run-all-compositor-stages-before-draw \
    --screenshot="$OUT/$1.png" "$BASE$2" >/dev/null 2>&1
  rm -rf "$profile"
  echo "saved $1.png"
}
shot landing        "/?theme=dark"                                                                      1440 900
shot dashboard      "/dashboard?theme=dark"                                                             1440 1000
shot datasets       "/datasets?theme=dark"                                                              1440 900
shot passport       "/datasets/cpcb-aqi-realtime?tab=passport&theme=dark"                               1440 1100
shot insights       "/insights?theme=dark"                                                              1440 900
# Map views (explore-*.jpg) need WebGL plus a real-time worker, so capture them from a normal browser window.
# Compare (Recharts animation) and mobile views are captured in a real browser; headless Chrome enforces a ~500px minimum width.
