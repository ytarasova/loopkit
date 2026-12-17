#!/bin/sh
# A fake `tmux` for the level tests: prints $FAKE_TMUX_OUT (what `display-message -p` would), or sleeps $FAKE_TMUX_SLEEP
# seconds first, or fails when $FAKE_TMUX_FAIL is set. The tests copy it to <tmpdir>/tmux and put that dir on PATH.
[ -z "$FAKE_TMUX_FAIL" ] || exit 1
[ -z "$FAKE_TMUX_SLEEP" ] || exec sleep "$FAKE_TMUX_SLEEP"
printf '%s\n' "$FAKE_TMUX_OUT"
