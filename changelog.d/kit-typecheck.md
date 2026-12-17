A type check, in the local loop and in CI.

| Change | Where |
| --- | --- |
| `uvx pyright@1.1.414` (basic mode, Python 3.10) over the kit's Python, and `tsc --noEmit` (strict) over `hooks/hive.ts` and its test; the engine's own types are `any` stand-ins, so calls into the engine are not checked. A `typecheck` job in CI runs both. | `pyrightconfig.json`, `tsconfig.json`, `.github/typecheck/claude-code.d.ts`, `.github/workflows/ci.yml`, `README.md` |
| The 109 basic-mode findings are cleared: type-only edits, targeted `# pyright: ignore[rule]` with a reason, and per-file rule switches in tests where a failed match raises and fails the test. | the Python scripts and `tests/` |

### Upgrading from <prev>

Nothing to change. A repo with its own copy of the kit may add the same two commands to its CI.

