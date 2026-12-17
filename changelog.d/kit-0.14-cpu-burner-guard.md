| Change | Where |
| --- | --- |
| In an L0-L3 session (a session with no level is untouched) the shell guard refuses a Bash command with `no CPU burners: fake slowness in the test; to answer a prompt, use the installer's -y, or printf 'y\n' \|` when a command it runs is `yes`, `stress` or `stress-ng` (or a path ending in one), or when it has a `while true`, `while :` or `until false` loop and no `sleep` word anywhere in the command (a literal text check). `yes \| installer` is refused too. | `hooks/shell_guard.py`, `tests/test_shell_guard.py` |

