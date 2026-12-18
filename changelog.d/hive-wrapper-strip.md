The hive reads a sender's header again: the host now wraps every peer message in a `cross-session-message` tag, and the receiver strips that one outer wrapper before it looks for the `[hive {...}]` line.

| Change | Where |
| --- | --- |
| In `receipt()`, strip exactly one outermost wrapper (open line with a numeric socket id, one `\n`, one close tag) and run the unchanged header checks on the inner text; an odd or absent shape is left as it was, so it is framed as before. The wrapper's pid and name are parsed by the exported `unwrap` helper, trusted for nothing and unused for now. Tests cover the three recorded host samples and the odd shapes. | `hooks/hive.ts`, `hooks/hive.test.ts` |
