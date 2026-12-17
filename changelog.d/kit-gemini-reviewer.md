`check-pr.py` accepts a `gemini-<name>-<level>` model as a reviewer.

| Change | Where |
| --- | --- |
| A Review line, the Self-review line and the Owner read line may name a gemini model (`gemini-<name>-<level>`). R2's Review accepts opus, fable or a gemini model ending in `-xhigh`; a gemini model at any other level does not satisfy R2. The refusal messages name the accepted forms. | `skills/write-goal/scripts/check-pr.py`, `skills/write-goal/SKILL.md`, `skills/write-goal/references/evidence.md` |

