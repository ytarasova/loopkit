heavy's slot count can follow the machine's CPUs (owner, 2026-12-18: "make it a function of cpus if possible", with local and remote slots kept apart).

| Change | Where |
| --- | --- |
| `HEAVY_SLOTS` or `<lock>.slots` may be `cpus/<d>`: this machine's CPUs divided by d, at least 1, so one slots file fits any machine | `bin/heavy`, `tests/test_heavy.py` |
