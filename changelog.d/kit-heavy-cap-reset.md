| Change | Where |
| --- | --- |
| A `[repo <path>]` header's `cap=` was lost whenever another header followed it in the checks file, so that repo's checks ran uncapped. The matching header's cap now survives later headers; with several matching headers the last one's cap wins, as before. | `bin/heavy`, `tests/test_heavy.py` |

