# Game update safety: how the translation survives a new Stardew Valley version

Issue #64. Question: when ConcernedApe ships a 1.6.x patch or a future 1.7, which of our mappings keep working, which
break, how do we notice, and what do we do?

Two different things can break, and they need different answers:

1. **The repo's data** (`data/translations/`, the master database): every row is keyed by asset + key and carries the
   hash of the English it was translated from. After an update we re-extract, import and rebuild. This is safe as
   long as a changed line is *detected*; the hash does that.
2. **A released pack on a newer game** (a player updates the game before we release a rebuilt pack). Content Patcher
   applies the old patches to the new assets. This is the real risk: some patch kinds keep working, some silently
   show stale text, and whole-entry event scripts can *undo* ConcernedApe's changes to an event.

## What the pack patches (numbers from the 2026-12-07 export)

| Kind | Rows | How the pack patches it |
|---|---|---|
| `Strings/*` keys | 7 853 | `EditData` `Entries`, whole string per key |
| Dialogue (`Characters/Dialogue/*`, `Strings/schedules/*`, `Data/EngagementDialogue`, `Strings/…/Dialogue`) | 3 516 | `Entries`, whole string per key |
| Event scripts (`Data/Events/*`, festival scripts, scripts inside string assets) `#q` | 2 233 | `Entries`, the *whole script* rebuilt from the English with our segments in it |
| Festival plain lines, mail, secret notes, TV plain lines, ExtraDialogue | 1 133 | `Entries`, whole string |
| Records, positional fields `#f` (hats, Quests, NPCGiftTastes, Achievements, Monsters, Boots, Bundles, TV/CookingChannel) | 856 | `Fields` edit: field *index* within a `/` (or `^`) separated string |
| `Strings/credits` (a JSON list) | 35 | `Entries` keyed by the English line itself (or `#N`) |
| `EditImage` areas / whole-image `Load`s | 62 / 2 | `FromArea`→`ToArea` rectangles on vanilla sheets |
| Font glyphs (Font Smasher) | 5 fonts | glyphs cut from vanilla font sheets; Font Smasher's glyph data |

## Per kind: rating, what breaks, detection, what to do

Ratings: **safe** (keyed by a stable ID; a change is a plain text change), **fragile** (position- or text-keyed: a
nearby change shifts or orphans the mapping), **dangerous** (an old pack can damage new game content).

### Data assets keyed by IDs vs positional fields: fragile (`#f`), mostly moot for 1.6 items

- 1.6 moved most item data from slash-delimited strings to data models keyed by unique string IDs: objects live in
  `Data/Objects` (was `Data/ObjectInformation`), each entry an `ObjectData` with `DisplayName`/`Description` fields
  that point into `Strings/Objects` etc. ([Migrate to 1.6](https://stardewvalleywiki.com/Modding:Migrate_to_Stardew_Valley_1.6),
  [Modding:Items](https://stardewvalleywiki.com/Modding:Items)). We therefore translate item names in `Strings/*`
  (safe), not in `Data/*`.
- What is still a delimited string in 1.6.15, and what we patch with `Fields`: `Data/hats`, `Data/Boots`,
  `Data/Monsters`, `Data/Quests`, `Data/NPCGiftTastes`, `Data/Bundles`, `Data/TV/CookingChannel`, `Data/Achievements`
  (`^`). Content Patcher's `Fields` key for a delimited string is "the field index (starting at zero)"
  ([CP EditData](https://github.com/Pathoschild/StardewMods/blob/develop/ContentPatcher/docs/author-guide/action-editdata.md)):
  purely positional. The entry key (hat ID, quest ID) is stable; the index is not.
- **Breaks when** a field is inserted or removed before ours (1.6 did exactly this to several formats, and turned
  others into models). In the repo: the field at index *i* now has different English → hash mismatch → imported as
  stale, not shipped. In an old pack on a new game: our text lands in whatever field now sits at index *i* (a name
  in a numeric field can crash parsing). If the asset becomes a data model (likely in 1.7 for the remaining ones,
  following 1.6's direction), `Fields` by index fails for every entry and CP logs errors; the text falls back to
  English.
- **Detect**: `en_hash` per field (`sdvet.update_check`: "shipped line changed"); the build's validator checks that each
  `Fields` index exists and is a text field.
- **Do**: re-extract, `update_check`, rebuild; if an asset became a model, teach `sdvet.extract` the new field names
  (`Fields` by name is stable).

### `Strings/*` keys: safe

- Keys are names (`Strings/UI: AGO_CCB_Tooltip`) or source-file IDs (`StringsFromCSFiles: Event.cs.1234`); the game
  looks them up by key, so an English edit changes only that value.
- Moves do happen: in 1.6.9 "many of the 1.6 translations were moved from `Strings/1_6_Strings` into
  `Strings/BigCraftables`, `Strings/Objects`, and `Strings/Tools`"
  ([Migrate to 1.6.9](https://stardewvalleywiki.com/Modding:Migrate_to_Stardew_Valley_1.6.9)). A move is
  "removed" in one asset plus "new" in another; an old pack keeps patching the old key (harmless, just unused) and the
  moved line shows English.
- **Detect**: `update_check` lists removed and new keys per asset and new assets (e.g. a `Strings/1_7_Strings`).
- **Do**: for a moved line with identical English (same hash), carry the translation over by hash (a cheap
  follow-up: match removed+new rows with equal `en_hash`).

### Dialogue keys: safe

- `Characters/Dialogue/<NPC>` keys are day/season/heart/location names (`summer_Wed`, `Introduction`); 1.6.9 *added*
  new keys ([Migrate to 1.6.9](https://stardewvalleywiki.com/Modding:Migrate_to_Stardew_Valley_1.6.9)). New keys show
  English until translated; edited lines are caught by the hash. An old pack overrides an edited English line with
  the old translation, which is a content regression but not a breakage.

### Event scripts (`#q` rows, PR #53): fragile in the repo, dangerous in an old pack

- An event entry's key is the event ID *plus its preconditions*, slash-separated
  ([Modding:Event data](https://stardewvalleywiki.com/Modding:Event_data)); our row key is that whole key plus `#q<N>`,
  the N-th quoted dialogue segment. So:
  - an edited **precondition** changes the key: all of the event's rows are "removed" + "new", even though the dialogue
    is the same;
  - an **added or removed dialogue command** shifts N for every later segment: each shifted row's English differs from
    its hash → stale. (Two identical segments swapping places would not be caught; rare.)
  - an edited **non-dialogue command** (movement, timing, a bug fix) changes nothing we key on: the build rebuilds the
    script from the *new* English and keeps those fixes.
- **Dangerous in an old pack**: Content Patcher can't edit one quoted segment, so the pack ships the whole script as an
  `Entries` value. On a newer game that replaces ConcernedApe's new script with our copy of the old one: bug fixes
  in the event are undone, and if the event's key changed the old entry is *added* as an extra event that the new
  preconditions don't expect. This is the biggest update risk we have.
- **Detect**: hashes per segment; removed/new keys per event asset (`update_check`).
- **Do**: rebuild and release promptly after every game update; tell players to update the pack with the game (see
  safeguards). Longer term, match moved events by the multiset of segment hashes (a precondition edit then maps
  cleanly to the new key).

### Credits (`Strings/credits`): fragile

- A JSON list; Content Patcher keys list-of-strings entries by the string itself ("the string itself for simple string
  lists"; `#index` is "fragile", [CP EditData](https://github.com/Pathoschild/StardewMods/blob/develop/ContentPatcher/docs/author-guide/action-editdata.md)),
  so the pack keys each translated line by its English text, falling back to `#N` for duplicates.
- **Breaks when** an English credits line changes: the old key no longer exists and CP appends our line at the end (a
  stray line in the credits), or with `#N` keys a line inserted above shifts everything.
- **Detect**: per-index hash (`update_check`); the build skips rows whose English no longer sits at their index.
- **Do**: rebuild. 35 lines, low stakes.

### Mail, festivals, TV, movies: safe to fragile

- `Data/mail` keys are mail IDs (safe). `Data/Festivals/<id>` plain lines are keyed by NPC/line IDs (safe); the
  festival *scripts* are event scripts (above). `Data/TV/TipChannel` is keyed by day (safe);
  `Data/TV/CookingChannel` is positional fields (fragile, above). Movies' text lives in `Strings/Movies` (safe).
- Mail text contains commands (`%item`, `[#]` titles); a changed command changes the hash and the row goes stale.

### `EditImage` areas: fragile, silent

- Each patch writes a rectangle at fixed coordinates of a vanilla sheet (`LooseSprites/Cursors`, `Billboard`, map
  tilesheets, `Movies` …). If the sheet's layout changes, nothing errors: the old pack paints our text over whatever
  sprite now sits there. Content Patcher even grows the target when `ToArea` runs past the bottom: "the image will be
  resized automatically to fit"
  ([CP EditImage](https://github.com/Pathoschild/StardewMods/blob/develop/ContentPatcher/docs/author-guide/action-editimage.md)).
  The 1.6.15 files have a separate `LooseSprites/Cursors_1_6` sheet next to `Cursors` (new sprites went into a new
  sheet), but nothing stops a 1.7 from redrawing an existing one.
- **Detect**: `data/translations/source-hashes.json` stores a pixel hash (RGBA pixels, not the PNG bytes) of every
  `EditImage` target area and every area with an image decision, plus the size and hash of every patched sheet and its
  official language variants (we cut letters from those). `update_check` reports "image area changed", "sheet size
  changed" and "sheet pixels changed". A changed area means: redo that area; a changed sheet with unchanged areas is
  usually harmless (another sprite was edited).
- **Do**: re-run `tools/make_textures.py` (recipes cut from the new art), look at every changed area before
  releasing. Since issue #81 this is enforced: every packaging run rebuilds the images and compares them with their
  approved fingerprints (`data/translations/image-fingerprints.json`); an area drawn on changed art fails with
  "new game art" and must be approved again in the Images tab, and the release lists it as "game art changed
  upstream".

### Custom font glyphs (š ž „ “ ” … –) and font sheets: fairly safe

- The glyph bundle is cut from vanilla glyphs (`Fonts/SpriteFont1|SmallFont|tinyFont`, `LooseSprites/font_bold|
  font_colored`) and added through Font Smasher; vanilla fonts are never replaced. A new character set or a redrawn
  font only makes our added glyphs look slightly different from the new vanilla letters; if Font Smasher's data
  format changes, the full-text mode stops and the pack falls back to the sh/zh text (the `HasMod` gate).
- **Detect**: `source-hashes.json` has a pixel hash of each font sheet and a hash of each SpriteFont's JSON (glyph
  map); "font data changed" / "sheet pixels changed" → re-run `tools/make_glyphs.py` and `tools/font_audit.py`.

## Safeguards

Implemented in this change:

- **English hash per row** in the committed export (`en_hash`, also for untranslated rows) and an import that turns a
  mismatch into a *stale* draft (not shipped, not dropped, listed in the report and the review tool).
- **Pixel hashes** of every patched/decided image area, sheet and font (`source-hashes.json`), refreshed by
  `sdvet.export_translations` or `sdvet.update_check --write`.
- **`sdvet.update_check`**: compares a new game's unpacked files with the committed hashes and reports new, changed and
  removed lines, assets, areas, sheets and fonts (exit status 1 when anything differs). No database needed.

Recommended next:

1. **Update routine**: unpack the new version → `update_check --report` → re-extract into the master (changed English
   drops drafts and scores, keeps reviews: re-review those) → import/translate the stale and new rows → rebuild →
   release *the same day if possible*, with the game version in the release notes.
2. **Carry moved lines by hash**: when a key disappears and a new key with the same `en_hash` appears (string moves,
   event precondition edits), reuse the translation automatically and list it in the report.
3. **Record the game version** the pack was built against in the manifest/description and the release notes, so a
   player on a newer game knows to update.
4. **Event scripts in old packs**: consider gating the event-script patches on the game version they were built for
   (if a Content Patcher condition for it is available), so an outdated pack falls back to English events instead of
   overriding new ones. Not done: needs checking Content Patcher's tokens first.

Sources: [Modding:Migrate to Stardew Valley 1.6](https://stardewvalleywiki.com/Modding:Migrate_to_Stardew_Valley_1.6),
[Modding:Migrate to Stardew Valley 1.6.9](https://stardewvalleywiki.com/Modding:Migrate_to_Stardew_Valley_1.6.9),
[Modding:Event data](https://stardewvalleywiki.com/Modding:Event_data), [Modding:Items](https://stardewvalleywiki.com/Modding:Items),
[Content Patcher EditData](https://github.com/Pathoschild/StardewMods/blob/develop/ContentPatcher/docs/author-guide/action-editdata.md),
[Content Patcher EditImage](https://github.com/Pathoschild/StardewMods/blob/develop/ContentPatcher/docs/author-guide/action-editimage.md).
The wiki pages refused automated fetching (HTTP 403); the wiki facts above come from search excerpts of those pages
and should be re-checked against the live pages. The row counts and patch kinds come from this repo's export.
