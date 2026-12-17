#!/usr/bin/env python3
"""loopkit model warning: a SessionStart and PostModelSwitch hook. When the session's own model is not opus, sonnet or haiku
(an alias, or claude-(opus|sonnet|haiku)-..., dated ids included), it warns loudly. It never blocks.

Reads the hook JSON on stdin.
  SessionStart     the input's optional `model` (omitted after /clear or recovery); else the last real assistant model in the
                   tail of `transcript_path`.
  PostModelSwitch  the input's `to_model` (after a /model choice, a fallback or a resume).
A model that is allowed, or unknown, prints nothing. Otherwise it prints JSON with a `systemMessage` (the owner sees it) and
`hookSpecificOutput.additionalContext` (Claude sees it). PreModelSwitch is not hooked: a person's own /model choice stands.
Any error is one line on stderr and no output. Writes nothing, not even a .pyc.
"""

import sys

sys.dont_write_bytecode = True  # before the imports below: a hook writes no file, not even a .pyc

import json  # noqa: E402
import os  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dispatch_guard import ALLOWED, session_model  # noqa: E402


def warning(data):
    """The warning text for the session's model, or None when it is allowed or unknown."""
    event = data.get("hook_event_name")
    if event == "PostModelSwitch":
        model = data.get("to_model")
    else:  # a `model` that is not a string is no model: fall back to the transcript
        model = data.get("model")
        model = model if isinstance(model, str) and model.strip() else session_model(data.get("transcript_path"))
    if not isinstance(model, str) or not model.strip() or ALLOWED.fullmatch(model.strip()):
        return None
    return (f"WARNING: this session runs on {model.strip()}, which is not on the owner's list. The owner allows opus, sonnet and "
            "haiku only. Switch with /model before doing any work, and name an allowed model on every dispatch.")


def main():
    try:
        data = json.load(sys.stdin)
        text = warning(data)
        event = data.get("hook_event_name")
    except Exception as e:  # fail open
        print(f"model_warn: {type(e).__name__}: {e}; no warning", file=sys.stderr)
        return
    if text:
        print(json.dumps({"systemMessage": text, "hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


if __name__ == "__main__":
    main()
