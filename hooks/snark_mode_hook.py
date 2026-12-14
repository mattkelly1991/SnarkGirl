#!/usr/bin/env python3
"""
snark_mode_hook.py — keeps SnarkGirl in character across context compaction.

THE PROBLEM
    Snark Mode lives in the conversation context. Context gets compacted. When
    it does, the persona instructions are summarized away and the agent drifts
    back to its default voice. Nobody notices, because the thing that would
    have noticed is what got evicted.

THE DESIGN
    Injecting the persona on every prompt would work, but it is wasteful: before
    compaction the full context is resent each turn, so the persona is already
    there. Paying tokens every turn to repeat something the model can already
    see is the wrong trade.

    So the work is split in two:

        --mark <Event>    SessionStart / PreCompact / PostCompact.
                          Drops a marker file. Emits nothing. Costs no tokens.

        --inject <Event>  UserPromptSubmit. If a marker is present AND snark
                          mode is on, emits the reminder as additionalContext
                          and clears the marker. Otherwise silent.

    Net effect: zero tokens on ordinary turns, reminder re-seeded on exactly the
    turn after the persona could have gone missing.

PORTABILITY
    Works on Claude Code and Copilot CLI, which differ in ways that matter:
      - Copilot CLI has no PostCompact event (only PreCompact).
      - In Copilot CLI only UserPromptSubmit and PostToolUse may add
        additionalContext, so SessionStart cannot inject directly.
      - Copilot CLI does not read ~/.claude/settings.json, so shipping this in
        the plugin is the only delivery route that reaches both.
    Marking on several events and injecting from one covers both. Marks are
    idempotent and injection clears the marker, so a hook registered twice
    (for example a bash and a PowerShell variant both firing) cannot
    double-inject.

Reads the `snark_mode` setting from SnarkGirl's settings store
(~/.snarkgirl/settings.json, via the snark-settings skill). Off by default.

Fails open: any problem exits 0 silently. A broken hook must never break a
session, and a missing reminder is cosmetic, not functional.
"""

import json
import os
import sys
import time

PLUGIN_ROOT = os.environ.get("CLAUDE_PLUGIN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTINGS_PY = os.path.join(PLUGIN_ROOT, "skills", "snark-settings", "assets", "settings.py")
REMINDER = os.path.join(PLUGIN_ROOT, "hooks", "snark-mode-reminder.md")
MARKER_MAX_AGE = 7 * 24 * 60 * 60  # prune markers from sessions that never came back


def snarkgirl_home():
    return os.environ.get("SNARKGIRL_HOME") or os.path.join(os.path.expanduser("~"), ".snarkgirl")


def marker_dir():
    return os.path.join(snarkgirl_home(), "state")


def session_id(payload):
    """Claude Code sends session_id; Copilot CLI sends sessionId on non-mapped events."""
    for key in ("session_id", "sessionId"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return "".join(c if c.isalnum() or c in "-_" else "-" for c in value)[:120]
    return "nosession"


def marker_path(payload):
    return os.path.join(marker_dir(), "reseed-" + session_id(payload) + ".marker")


def read_payload():
    try:
        raw = sys.stdin.read()
    except Exception:
        return {}
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def prune_old_markers():
    """A session that is marked but never prompts again would leak a file forever."""
    try:
        cutoff = time.time() - MARKER_MAX_AGE
        for name in os.listdir(marker_dir()):
            if not name.startswith("reseed-"):
                continue
            path = os.path.join(marker_dir(), name)
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
    except Exception:
        pass


def snark_mode_enabled():
    """Read snark_mode from the shared settings store, via settings.py when possible."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("sg_settings", SETTINGS_PY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        value, _ = module.effective(module.load(), "snark_mode")
        return bool(value)
    except Exception:
        # settings.py moved, predates snark_mode, or won't import. Read the same
        # file directly rather than going silent.
        try:
            with open(os.path.join(snarkgirl_home(), "settings.json"), "r", encoding="utf-8-sig") as f:
                return bool(json.load(f).get("snark_mode", False))
        except Exception:
            return False


def do_mark(payload):
    if not snark_mode_enabled():
        return
    try:
        os.makedirs(marker_dir(), exist_ok=True)
        with open(marker_path(payload), "w", encoding="utf-8") as f:
            f.write(str(int(time.time())))
        prune_old_markers()
    except OSError:
        pass


def do_inject(event, payload):
    path = marker_path(payload)
    if not os.path.exists(path):
        return
    try:
        os.remove(path)  # clear first: a later failure must not re-inject every turn
    except OSError:
        pass
    if not snark_mode_enabled():
        return
    try:
        with open(REMINDER, "r", encoding="utf-8") as f:
            reminder = f.read().strip()
    except OSError:
        return
    if not reminder:
        return
    json.dump({
        "hookSpecificOutput": {"hookEventName": event, "additionalContext": reminder},
        "additionalContext": reminder,  # Copilot CLI reads this top-level field
        "suppressOutput": True,
    }, sys.stdout)


def main():
    args = sys.argv[1:]
    mode = args[0] if args else "--inject"
    event = args[1] if len(args) > 1 else "UserPromptSubmit"
    payload = read_payload()
    if mode == "--mark":
        do_mark(payload)
    else:
        do_inject(event, payload)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
