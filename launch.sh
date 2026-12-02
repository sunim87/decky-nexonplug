#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
data="$PWD"

steam="${NEXONPLUG_STEAM_CLIENT:-$HOME/.steam/steam}"
common="$steam/steamapps/common"
proton="${NEXONPLUG_INSTALL_PROTON:-$common/Proton 10.0/proton}"
runtime="${NEXONPLUG_INSTALL_RUNTIME:-$common/SteamLinuxRuntime_sniper/_v2-entry-point}"
export STEAM_COMPAT_CLIENT_INSTALL_PATH="$steam"
export STEAM_COMPAT_DATA_PATH="$data/compatdata"
mkdir -p -- "$STEAM_COMPAT_DATA_PATH"

drive="$STEAM_COMPAT_DATA_PATH/pfx/drive_c"
find_launcher() {
    if [[ -d "$drive" ]]; then
        find "$drive" -type f -iname 'NexonPlug.exe' -print -quit
    fi
}

run_windows() {
    "$runtime" --verb=waitforexitandrun -- "$proton" waitforexitandrun "$@"
}

if [[ "${1:-}" == "--install" ]]; then
    ngm="$drive/ProgramData/Nexon/NGM/NGM.exe"
    wineserver="${proton%/*}/files/bin/wineserver"
    if [[ ! -f "$ngm" ]]; then
        echo 'NEXON_STAGE ngm'
        run_windows "$data/Install_NGM.exe" &
        installer_pid=$!
        for attempt in {1..110}; do
            kill -0 "$installer_pid" 2>/dev/null || break
            if [[ -s "$ngm" ]] && xdotool search --onlyvisible --name '^Nexon Game Manager: Install Complete$' >/dev/null 2>&1; then
                WINEPREFIX="$STEAM_COMPAT_DATA_PATH/pfx" "$wineserver" -k
                break
            fi
            window="$(xdotool search --onlyvisible --name '^Nexon Installer$' 2>/dev/null | head -n1 || true)"
            if [[ ! -s "$ngm" && -n "$window" && $((attempt % 4)) == 0 ]]; then
                read -r left top width height < <(xwininfo -id "$window" | awk '
                    /Absolute upper-left X:/ { x=$NF }
                    /Absolute upper-left Y:/ { y=$NF }
                    /Width:/ { w=$NF }
                    /Height:/ { h=$NF }
                    END { print x, y, w, h }')
                if [[ "$width" == 480 && "$height" == 491 ]]; then
                    xdotool windowfocus "$window" || continue
                    sleep 0.2
                    if [[ $((attempt % 8)) == 0 ]]; then
                        xdotool key --window "$window" --delay 300 Tab Tab Return 2>/dev/null || true
                    else
                        xdotool mousemove "$((left + 325))" "$((top + 427))" mousedown 1
                        sleep 0.2
                        xdotool mouseup 1
                    fi
                fi
            fi
            sleep 1
        done
        [[ -s "$ngm" ]] || exit 1
        wait "$installer_pid" || true
    fi
    echo 'NEXON_STAGE launcher'
    launcher="$(find_launcher)"
    if [[ -n "$launcher" ]]; then
        cd -- "$(dirname -- "$launcher")"
        run_windows "$launcher" &
    else
        run_windows "$ngm" "ngm://launch/" "-mode:pluglaunch" &
    fi
    ngm_pid=$!
    for _ in {1..150}; do
        if [[ -s "$drive/Nexon/NexonPlug/NexonPlug.exe" &&
              -s "$drive/Nexon/NexonPlug/libcef.dll" ]] &&
           xdotool search --onlyvisible --name '^(넥슨플러그|NEXON PLUG)$' >/dev/null 2>&1; then
            echo 'NEXON_STAGE verified'
            WINEPREFIX="$STEAM_COMPAT_DATA_PATH/pfx" "$wineserver" -k
            wait "$ngm_pid" || true
            exit 0
        fi
        kill -0 "$ngm_pid" 2>/dev/null || break
        sleep 1
    done
    exit 1
fi

exec 9>> "$data/launch.lock"
if ! flock -n 9; then
    printf '[%s] NexonPlug is already running or installation is in progress.\n' "$(date -Is)" >> "$data/launch.log"
    exit 1
fi
if [[ -f "$data/launch.log" ]] && (( $(wc -c < "$data/launch.log") > 262144 )); then
    mv -f -- "$data/launch.log" "$data/launch.previous.log"
fi
exec >> "$data/launch.log" 2>&1
printf '\n[%s] NexonPlug start\n' "$(date -Is)"
trap 'rc=$?; printf "[%s] NexonPlug exit: %s\n" "$(date -Is)" "$rc"' EXIT
launcher="$(find_launcher)"
if [[ -z "$launcher" ]]; then
    echo 'NexonPlug.exe was not found in the managed Proton prefix.'
    exit 1
fi
cd -- "$(dirname -- "$launcher")"
setup_login() {
    command -v flatpak >/dev/null && flatpak info org.mozilla.firefox >/dev/null 2>&1 || return 0
    [[ -n "${GAMESCOPE_WAYLAND_DISPLAY:-}" || "${XDG_CURRENT_DESKTOP:-}" == gamescope ]] || return 0
    /usr/bin/python3 "$data/setup-login.py" || return 1

    local selected_runtime="$runtime" selected_proton="$proton" arg
    for arg in "$@"; do
        case "${arg##*/}" in
            _v2-entry-point) selected_runtime="$arg" ;;
            proton) selected_proton="$arg" ;;
        esac
    done
    local marker="$STEAM_COMPAT_DATA_PATH/.nexonplug-login-v1"
    if [[ ! -f "$marker" ]]; then
        "$selected_runtime" --verb=run -- "$selected_proton" runinprefix reg.exe add \
            'HKCU\Software\Wine\WineBrowser' /v Browsers /t REG_SZ \
            /d "$data/open-login-browser.sh,xdg-open" /f >/dev/null 2>&1 || return 1
        touch -- "$marker"
    fi
}
setup_login "$@" || echo 'NexonPlug could not initialize its Google login bridge.'
if (( $# )); then
    # Steam supplies its selected Proton and runtime as the launch command.
    for arg in "$@"; do
        if [[ "${arg##*/}" == proton ]]; then
            printf 'Steam Proton: %s\n' "$arg"
            break
        fi
    done
    "$@" &
else
    run_windows "$launcher" &
fi
launcher_pid=$!
if [[ -n "${GAMESCOPE_WAYLAND_DISPLAY:-}" && -n "${DISPLAY:-}" ]] &&
   command -v xdotool >/dev/null && command -v xprop >/dev/null; then
    while kill -0 "$launcher_pid" 2>/dev/null; do
        window="$(xdotool search --onlyvisible --name '^(넥슨플러그|NEXON PLUG)$' 2>/dev/null | head -n1 || true)"
        if [[ -n "$window" ]]; then
            owner="$(xdotool getwindowpid "$window" 2>/dev/null || true)"
            if [[ "$owner" =~ ^[0-9]+$ ]]; then
                # Gamescope can paint the launcher's 1%-opaque shadow as an opaque layer.
                while read -r candidate; do
                    [[ "$candidate" != "$window" ]] || continue
                    if xprop -id "$candidate" _NET_WM_WINDOW_OPACITY 2>/dev/null |
                        grep -qx '_NET_WM_WINDOW_OPACITY(CARDINAL) = 16843009'; then
                        xdotool windowunmap "$candidate" 2>/dev/null || true
                    fi
                done < <(xdotool search --onlyvisible --pid "$owner" 2>/dev/null || true)
            fi
        fi
        sleep 2
    done
fi
wait "$launcher_pid"
