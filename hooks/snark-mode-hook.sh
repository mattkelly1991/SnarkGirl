#!/bin/sh
# Resolves a working Python, then runs snark_mode_hook.py.
#
# Why a resolver instead of hardcoding an interpreter: `python3` is missing on
# many Windows installs (and on some it is the Microsoft Store stub), while bare
# `python` is missing on many Linux distros. Neither name is portable alone.
#
# Usage: snark-mode-hook.sh --mark|--inject <HookEventName>
# Fails open: no usable Python means exit 0, never a broken session.
dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for p in python3 python py; do
  if command -v "$p" >/dev/null 2>&1; then
    exec "$p" "$dir/snark_mode_hook.py" "$1" "$2"
  fi
done
exit 0
