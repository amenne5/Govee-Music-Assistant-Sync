#!/bin/bash
# Installs Govee Lights Sync into the Music Assistant app on Home Assistant OS.
# Run it from the "Advanced SSH & Web Terminal" app (Protection mode off, so it can reach Docker).
#
#   haos-install.sh install   copy the plugin into the app now and restart it
#   haos-install.sh watch     keep checking, and put the plugin back after an app update or restart
#   haos-install.sh uninstall stop the watcher, remove the plugin from the app and restart it
#
# Installs the newest release (vX.Y.Z tag). Set GOVEE_REF to install another tag or a branch, such as
# main. The watcher re-copies whatever the last install fetched; it does not update the plugin by itself.
set -u
REPO=https://github.com/amenne5/Govee-Music-Assistant-Sync.git
REF=${GOVEE_REF:-}
SRC=/share/govee/src

# The Music Assistant app's container: app_<repo>_music_assistant (older Supervisor: addon_...).
# Set MA_CONTAINER to pick one yourself.
container() {
  if [ -n "${MA_CONTAINER:-}" ]; then
    echo "$MA_CONTAINER"
  else
    docker ps --format '{{.Names}}' | grep -E '^(app|addon)_[^_]+_music_assistant(_beta)?$' | head -n1
  fi
}

# The newest vX.Y.Z tag, or main when there is no release yet.
latest_release() {
  tag=$(git ls-remote --tags --refs "$REPO" 'v*' | sed -n 's|.*refs/tags/\(v[0-9]*\.[0-9]*\.[0-9]*\)$|\1|p' \
    | sort -t. -k1.2,1n -k2,2n -k3,3n | tail -n1)
  echo "${tag:-main}"
}

fetch() {
  mkdir -p /share/govee
  [ -n "$REF" ] || REF=$(latest_release)
  if [ -d "$SRC/.git" ]; then
    git -C "$SRC" fetch -q origin "$REF" && git -C "$SRC" checkout -q -f FETCH_HEAD
  else
    rm -rf "$SRC"   # a clone that was cut short
    git clone -q --branch "$REF" "$REPO" "$SRC"
  fi
}

dest() {
  docker exec "$C" python -c 'import music_assistant.providers as p; print(p.__path__[0])'
}

installed() {
  docker exec "$C" test -f "$(dest)/govee_lights_sync/manifest.json" 2>/dev/null
}

copy_in() {
  local d
  d=$(dest) || return 1
  docker exec "$C" rm -rf "$d/govee_lights_sync"
  docker cp "$SRC/govee_lights_sync" "$C:$d/"
}

case "${1:-install}" in
  install)
    C=$(container)
    if [ -z "$C" ]; then
      echo "Music Assistant is not running (no app_*_music_assistant container). Start it and try again."
      exit 1
    fi
    fetch || exit 1
    copy_in || exit 1
    docker restart "$C" >/dev/null || { echo "Could not restart $C"; exit 1; }
    echo "Installed $(git -C "$SRC" log --oneline -1). Music Assistant is restarting."
    ;;
  watch)
    [ -d "$SRC/.git" ] || fetch
    log() { echo "$(date '+%F %T') $*"; }
    fixes=()   # epoch seconds of recent reinstalls
    while true; do
      sleep 30
      C=$(container); [ -n "$C" ] || continue
      # Leave a freshly started container alone while it boots.
      started=$(date -d "$(docker inspect -f '{{.State.StartedAt}}' "$C")" +%s 2>/dev/null) || continue
      [ $(( $(date +%s) - started )) -ge 90 ] || continue
      installed && continue
      # Missing: confirm once more, so one odd read cannot trigger a restart.
      sleep 15
      installed && continue
      # At most 3 reinstalls an hour, so a real problem cannot become a restart loop.
      now=$(date +%s); keep=()
      for t in "${fixes[@]:-}"; do [ -n "$t" ] && [ $((now - t)) -lt 3600 ] && keep+=("$t"); done
      fixes=("${keep[@]:-}")
      if [ "${#keep[@]}" -ge 3 ]; then log "plugin still missing after 3 reinstalls this hour; waiting"; sleep 600; continue; fi
      log "plugin missing, reinstalling"
      if copy_in; then
        fixes+=("$now")
        docker restart "$C" >/dev/null
        log "reinstalled and restarted"
      else
        log "copy failed"
      fi
    done
    ;;
  uninstall)
    # Stop any running watcher first, so it cannot put the plugin back. Its pattern does not match this command.
    pkill -f 'haos-install.sh watch' 2>/dev/null
    C=$(container)
    if [ -n "$C" ]; then
      d=$(dest) && docker exec "$C" rm -rf "$d/govee_lights_sync"
      docker restart "$C" >/dev/null || echo "Could not restart $C"
    else
      echo "Music Assistant is not running; nothing to remove from it."
    fi
    rm -rf "$SRC" /share/govee/watch.log
    echo "Removed the plugin and stopped the watcher. If you added the watch line to init_commands, delete it too."
    ;;
  *) echo "usage: $0 install|watch|uninstall"; exit 2 ;;
esac
