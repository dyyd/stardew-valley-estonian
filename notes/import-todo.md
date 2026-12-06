# Import to-do (maps, mail, dialogue, events, other)

The full list quotes translated game lines, so it lives outside the repo in `~/sdvet/work/import-todo.md`.
Status (6 Dec 2026): done. The settled terms went into `glossary_decisions.json` and were applied by
`tools/fix_import_batches.py` (before import), `tools/import_grok_review.py`, `tools/apply_import_todo.py` and
`tools/apply_owner_notes_5.py`; their per-row data is in `~/sdvet/work/corrections/`.

Topics it covered, for reference:

- `[#]` mail-title separator spacing;
- term consistency of item, fish and monster names across the imported groups;
- festival names (now translated) and the Pierre'i genitive;
- formal *teie* kept on purpose in rows 2723 and 14337;
- English article slots of the `PurchasedItem_*` lines (shipped empty);
- one voice for the Hat Mouse;
- Grok 4.7 review import (separate `grok-review` candidate, flagged rows first in the queue);
- Secret Santa keys in `dialogue1`/`dialogue2` that must stay untranslated;
- open: re-run the Grok review for the mail, dialogue, events and other batches it has not covered.
