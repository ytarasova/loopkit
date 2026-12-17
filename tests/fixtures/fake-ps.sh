#!/bin/bash
# A stand-in `ps` for tests/test_heavy.py: whatever `ps -o lstart= -p <pid>` is asked, it prints $FAKE_PS_OUT (default: one
# fixed start time; set it empty to model a ps that prints nothing for a live pid).
echo "${FAKE_PS_OUT-Thu Dec 17 06:00:00 2026}"
