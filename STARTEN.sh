#!/usr/bin/env bash
set -Eeuo pipefail
ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
BOOTSTRAP_PYTHON="${VIDEOBATCH_BOOTSTRAP_PYTHON:-python3}"
DEBUG_LAUNCHER="$ROOT_DIR/scripts/debug_launcher.py"

# Diagnose und Hilfe dürfen keinen Start oder Update-Rückfall auslösen.
case "${1:-}" in
    --help|-h)
        if [[ $# -ne 1 ]]; then exit 2; fi
        printf '%s\n' \
            'VideoBatch Fast – sicherer Start' \
            '  bash ./STARTEN.sh          Prüfen, bei Bedarf reparieren und starten' \
            '  bash ./STARTEN.sh --check  Nur vorhandene Komponenten prüfen' \
            '  bash ./STARTEN.sh --no-repair  Start ohne automatische Installationen' \
            '  bash ./STARTEN.sh --help   Diese Hilfe anzeigen'
        exit 0
        ;;
    --check)
        if [[ $# -ne 1 ]]; then exit 2; fi
        JOURNAL="$(dirname -- "$ROOT_DIR")/.$(basename -- "$ROOT_DIR").update_pending.json"
        if [[ -e "$JOURNAL" || -L "$JOURNAL" ]]; then
            printf '%s\n' 'Update noch nicht abgeschlossen. Diagnose verändert nichts.' \
                'Für die Wiederherstellung den normalen Starter ohne --check verwenden.' >&2
            exit 78
        fi
        if ! command -v "$BOOTSTRAP_PYTHON" >/dev/null 2>&1; then
            printf '%s\n' 'Python 3 fehlt. Keine Reparatur ausgeführt.' >&2
            exit 127
        fi
        DIAGNOSTICS="$ROOT_DIR/scripts/user_diagnostics.py"
        if [[ ! -f "$DIAGNOSTICS" || -L "$DIAGNOSTICS" ]]; then
            printf '%s\n' 'Diagnosedatei fehlt oder ist ein Link. Projektpaket prüfen.' >&2
            exit 78
        fi
        export PYTHONDONTWRITEBYTECODE=1
        exec "$BOOTSTRAP_PYTHON" -B "$DIAGNOSTICS" --brief
        ;;
    --no-repair)
        if [[ $# -ne 1 ]]; then exit 2; fi
        JOURNAL="$(dirname -- "$ROOT_DIR")/.$(basename -- "$ROOT_DIR").update_pending.json"
        if [[ -e "$JOURNAL" || -L "$JOURNAL" ]]; then
            printf '%s\n' 'Update noch nicht abgeschlossen. Kein Start ohne Reparatur.' \
                'Für die Wiederherstellung den normalen Starter verwenden.' >&2
            exit 78
        fi
        export PYTHONDONTWRITEBYTECODE=1
        ;;
    --check-only)
        # Historischer interner Lifecycle-Test: echte UI_READY-Meldung nötig.
        if [[ $# -ne 1 ]]; then exit 2; fi
        ;;
    '')
        if [[ $# -ne 0 ]]; then exit 2; fi
        ;;
    *)
        printf 'Unbekannte Startoption: %s\n' "$1" >&2
        printf '%s\n' 'Hilfe: bash ./STARTEN.sh --help' >&2
        exit 2
        ;;
esac

# Der außerhalb des austauschbaren Programmordners liegende Starter bleibt
# verwendbar, auch wenn ein Update scripts/debug_launcher.py beschädigt.
EXTERNAL_STARTER="$(dirname -- "$ROOT_DIR")/.$(basename -- "$ROOT_DIR").independent_start.py"
# Ohne Reparatur keinen externen Altstarter aufrufen, der diese Option
# möglicherweise noch nicht kennt. Normale Updates behalten ihren Rettungsweg.
if [[ "${1:-}" != --no-repair && -f "$EXTERNAL_STARTER" && ! -L "$EXTERNAL_STARTER" ]]; then
    if ! command -v "$BOOTSTRAP_PYTHON" >/dev/null 2>&1; then
        printf 'Python 3 fehlt: %s\\n' "$BOOTSTRAP_PYTHON" >&2
        exit 127
    fi
    exec "$BOOTSTRAP_PYTHON" "$EXTERNAL_STARTER" "$ROOT_DIR" "$@"
fi

if ! command -v "$BOOTSTRAP_PYTHON" >/dev/null 2>&1; then
    printf '%s\n' \
        'VideoBatch konnte nicht gestartet werden.' \
        '' \
        "Problem: Python 3 ist nicht verfügbar oder nicht ausführbar ($BOOTSTRAP_PYTHON)." \
        'Lösung: Installieren Sie Python 3 und starten Sie STARTEN.sh danach erneut.' >&2
    exit 127
fi

if [[ ! -f "$DEBUG_LAUNCHER" ]]; then
    printf '%s\n' \
        'VideoBatch konnte nicht gestartet werden.' \
        '' \
        'Problem: Eine benötigte Startdatei fehlt.' \
        "Lösung: Entpacken Sie das vollständige VideoBatch-Projekt erneut. Fehlend: $DEBUG_LAUNCHER" >&2
    exit 127
fi

exec "$BOOTSTRAP_PYTHON" "$DEBUG_LAUNCHER" "$@"
