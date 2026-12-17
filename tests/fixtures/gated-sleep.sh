#!/bin/bash
# A stand-in `sleep` for tests/test_heavy.py: the n-th call touches $GATE_DIR/tick.n (the waiter is now in poll n's
# wait), then waits until $GATE_DIR/go.n or $GATE_DIR/go.all exists (at most 2400 x 0.05 s). The test steps a waiter
# through its polls one at a time, so no poll count depends on timing.
n=1; while [ -e "$GATE_DIR/tick.$n" ]; do n=$((n + 1)); done
touch "$GATE_DIR/tick.$n"
for _ in $(seq 2400); do { [ -e "$GATE_DIR/go.$n" ] || [ -e "$GATE_DIR/go.all" ]; } && break; /bin/sleep 0.05; done
