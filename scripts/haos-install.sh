#!/bin/bash
# Installs Govee Lights Sync into the Music Assistant app on Home Assistant OS.
# Run it from the "Advanced SSH & Web Terminal" app (Protection mode off, so it can reach Docker).
#
#   haos-install.sh install   copy the plugin into the app now and restart it
#   haos-install.sh watch     keep checking, and put the plugin back after an app update or restart
#
# Set GOVEE_REF to install a branch or tag other than main.
set -u
C=app_d5369777_music_assistant
REPO=https://github.com/amenne5/Govee-Music-Assistant-Sync.git
REF=${GOVEE_REF:-main}
SRC=/share/govee/src

fetch() {
  mkdir -p /share/govee
  if [ -d "$SRC/.git" ]; then
    git -C "$SRC" fetch -q origin "$REF" && git -C "$SRC" checkout -q -f FETCH_HEAD
  else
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
    fetch || exit 1
    copy_in || exit 1
    docker restart "$C" >/dev/null
    echo "Installed $(git -C "$SRC" log --oneline -1). Music Assistant is restarting."
    ;;
  watch)
    [ -d "$SRC/.git" ] || fetch
    while true; do
      if docker ps --format '{{.Names}}' | grep -qx "$C" && ! installed; then
        sleep 20   # let the app finish starting
        copy_in && docker restart "$C" >/dev/null
      fi
      sleep 30
    done
    ;;
  *) echo "usage: $0 install|watch"; exit 2 ;;
esac
