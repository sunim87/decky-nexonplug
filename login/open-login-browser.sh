#!/bin/bash
case "${1:-}" in
  https://login.nexon.com/*|https://accounts.google.com/*)
    /usr/bin/python3 "${0%/*}/send-login-url.py" "$1" 2>/dev/null && exit 0
    exec xdg-open "$@"
    ;;
  *) exec xdg-open "$@" ;;
esac
