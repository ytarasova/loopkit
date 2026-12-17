`check-pr.py` accepts a gemini model as a reviewer: only `gemini-4-neon-xhigh`.

| Change | Where |
| --- | --- |
| A Review line, the Self-review line and the Owner read line may name a gemini model, only `gemini-4-neon-xhigh`, as a whole token, at every risk level. R2's Review accepts opus, fable or `gemini-4-neon-xhigh`. Any other gemini name or level (`gemini-cli`, `gemini-4-neon-high`, `gemini-4-neon-xhigh/low`) is refused. The refusal messages name the accepted form. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/SKILL.md`, `skills/write-goal/references/evidence.md` |

