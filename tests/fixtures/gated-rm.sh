#!/bin/bash
# A stand-in `rm` for tests/test_heavy.py. On an owner file it announces itself ($GATE_DIR/cleaning), then waits until
# the test creates $GATE_DIR/go (at most 2400 x 0.05 s), then does the real rm: a heavy cleanup that stalls for exactly as
# long as the test wants, with no timing guess. Any other rm runs at once.
case "${!#}" in
  */owner)
    touch "$GATE_DIR/cleaning"
    for _ in $(seq 2400); do [ -e "$GATE_DIR/go" ] && break; sleep 0.05; done ;;
esac
exec /bin/rm "$@"
