Allow `L3` (`epic`/`worker`) main threads to edit code in sibling linked git worktrees of the same repository under the same parent folder as their `cwd` worktree.

| Change | Where |
| --- | --- |
| Allow `own_worktree_code_allowed()` when the edited linked worktree shares `--git-common-dir` and parent directory with the session's linked `cwd` worktree (still on a non-default branch, never `.git`, never main checkout, never another goal folder or repo) | `hooks/code_edit_guard.py` |
| Cover sibling linked worktree allowance and refusal of worktrees in another parent folder, another repo, `.git`, and the main checkout | `tests/test_code_edit_guard.py` |

Upgrading: no manual action needed. An epic session running from its goal state worktree can now edit code in sibling PR worktrees in the same parent directory.
