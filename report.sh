#!/bin/sh
# One-tap launcher for the Robot Battles Evolution & Matchup Report.
#
# Termux:  copy this into ~/.shortcuts/ (and/or ~/.termux/widget/dynamic_shortcuts/)
#          and chmod +x it -- tapping it starts the server and opens the
#          browser at http://127.0.0.1:8003/. Works copied, symlinked, or in-repo.
# Desktop: sh report.sh
#
# Deliberately POSIX sh with no shebang dependencies beyond /bin/sh.
set -eu

PY=$(command -v python3 2>/dev/null || command -v python 2>/dev/null || true)
if [ -z "$PY" ]; then
    echo "No python found. On Termux: pkg install python" >&2
    exit 1
fi

SELF=$0
case "$SELF" in
    */*) ;;
    *)
        if [ ! -e "$SELF" ] && [ ! -L "$SELF" ]; then
            SELF=$(command -v -- "$SELF" 2>/dev/null || printf '%s' "$SELF")
        fi
        ;;
esac
depth=0
while [ -L "$SELF" ] && [ "$depth" -lt 40 ]; do
    depth=$((depth + 1))
    DIR=$(CDPATH= cd -P -- "$(dirname -- "$SELF")" && pwd -P)
    BASE=$(basename -- "$SELF")
    TARGET=$(readlink "$DIR/$BASE" 2>/dev/null || true)
    [ -n "$TARGET" ] || break
    case "$TARGET" in
        /*) SELF=$TARGET ;;
        *)  SELF="$DIR/$TARGET" ;;
    esac
done
if [ -L "$SELF" ]; then
    RESOLVED=$("$PY" -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$SELF" 2>/dev/null || true)
    [ -n "$RESOLVED" ] && SELF=$RESOLVED
fi

HERE=$(CDPATH= cd -P -- "$(dirname -- "$SELF")" && pwd -P)

find_root() {
    for cand in "$1" "$2" "$HOME/combatRoboticsGame" "$HOME/RobotBattles"; do
        if [ -n "$cand" ] && [ -f "$cand/weight_tradeoffs.sh" ] && [ -d "$cand/scripts" ]; then
            (CDPATH= cd -P -- "$cand" && pwd -P)
            return 0
        fi
    done
    for cand in "$HOME"/* "$HOME"/*/*; do
        case "$cand" in "$HOME/storage" | "$HOME/storage/"*) continue ;; esac
        if [ -f "$cand/weight_tradeoffs.sh" ] && [ -d "$cand/scripts" ]; then
            (CDPATH= cd -P -- "$cand" && pwd -P)
            return 0
        fi
    done
    return 1
}

HERE=$(find_root "$HERE" "${ROBOT_BATTLES_DIR:-}" || true)
if [ -z "$HERE" ]; then
    echo "Could not locate the RobotBattles repository. Set ROBOT_BATTLES_DIR=/path/to/RobotBattles" >&2
    exit 1
fi

PORT="${REPORT_PORT:-8003}"
URL="http://127.0.0.1:${PORT}/robot_evolution_report.html"

REPORT_FILE="$HERE/scripts/output/robot_evolution_report.html"
if [ ! -f "$REPORT_FILE" ]; then
    echo "Report file not found at $REPORT_FILE" >&2
    echo "Run python3 scripts/optimize_robots.py first to generate the report." >&2
    exit 1
fi

# Android suspends background processes aggressively; a wake lock keeps the
# server alive while you are browsing the report. Harmless if not installed.
if command -v termux-wake-lock >/dev/null 2>&1; then
    termux-wake-lock || true
    trap 'termux-wake-unlock 2>/dev/null || true' EXIT INT TERM
fi

# Print network endpoints so user can open from phone when served from desktop/LAN
"$PY" - "$PORT" "$URL" <<'INFO' 2>/dev/null || true
import socket, sys
port = sys.argv[1]
url = sys.argv[2]
print("\n==========================================")
print(" Robot Battles Evolution Report")
print(f" Local URL:   {url}")
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("8.8.8.8", 80))
    ip = s.getsockname()[0]
    s.close()
    print(f" Network URL: http://{ip}:{port}/robot_evolution_report.html")
except Exception:
    pass
print("==========================================\n")
INFO

# Open the browser as soon as the port answers, then hand the terminal to the
# server so Ctrl-C (or closing the Termux session) stops it.
(
    tries=0
    while [ "$tries" -lt 40 ]; do
        if "$PY" - "$PORT" <<'PROBE' 2>/dev/null
import socket, sys
probe = socket.socket()
probe.settimeout(0.4)
sys.exit(0 if probe.connect_ex(("127.0.0.1", int(sys.argv[1]))) == 0 else 1)
PROBE
        then
            if command -v termux-open-url >/dev/null 2>&1; then
                termux-open-url "$URL"
            elif command -v termux-open >/dev/null 2>&1; then
                termux-open "$URL"
            elif command -v xdg-open >/dev/null 2>&1; then
                xdg-open "$URL" >/dev/null 2>&1
            elif command -v am >/dev/null 2>&1; then
                am start -a android.intent.action.VIEW -d "$URL" >/dev/null 2>&1
            else
                echo "Open $URL in your browser."
            fi
            exit 0
        fi
        tries=$((tries + 1))
        sleep 0.5
    done
    echo "Server did not come up on port $PORT; open $URL by hand." >&2
) &

cd "$HERE/scripts/output"
exec "$PY" -m http.server "$PORT" "$@"
