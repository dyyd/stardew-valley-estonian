# Fonts (š/ž) and text in images: research 2026-12-06

## š ž „ “ …
- **Font Smasher** (ichortower.FontSmasher, MIT, 1.1.1 2025-12-03, needs SMAPI 4.1.10+ and CP):
  adds glyphs to the vanilla pixel fonts via CP `EditData`: `LooseSprites/font_bold` (8x16 sprite +
  SpriteIndex) and `ichortower.FontSmasher/SpriteFont1|SmallFont|TinyFont` (SourceRect + ScaleMetrics).
  Patches can use `When: {Language: et}`. CP keys are case-insensitive: separate patches for Š/š.
  Sample pack adds macron letters. Not verified on 1.6.15; incompatible with Font Settings mod.
  https://github.com/ichortower/FontSmasher/blob/prod/docs/author-guide.md
- **Bielarusizatar** (github.com/lokar-lak/Stardew_Valley_git): ships whole replacement font XNBs/PNGs
  (`Load` Fonts/SpriteFont1, SmallFont, font_bold, font_colored) or a BmFont via `UseLatinFont:false` +
  `FontFile`. Redistributes modified game assets.
- Vanilla `FontFile` (BmFont) apparently replaces only SpriteText, not SpriteFont1/SmallFont (inferred).
- Recommendation: Font Smasher dependency, ~8 hand-drawn glyphs in vanilla pixel style.

## Text in images
- SMAPI `LoadLocalized` tries `<asset>.<locale>` first; whether a custom language's locale is its
  LanguageCode (`Cursors.et`) is unverified.
- Bielarusizatar replaces whole sheets (Billboard, Cursors, JunimoNote, JojaCDForm, ~20 map tilesheets).
- Preferred for us: CP `EditImage` with FromArea/ToArea on just the text pieces, `When: {Language: et}`.

## Inventory of image text (2026-12-06, issue #8 step 1)
- `tools/image_inventory.py` diffs every `<asset>.<locale>.png` / `<asset>_international.png` against the English
  image and clusters the changed pixels into rectangles: 38 assets have variants (Fonts/ skipped), 438 raw areas.
  No variant differs in size from English.
- Transcriptions and Estonian proposals live outside git (`~/sdvet/work/images/transcriptions.json`); the
  owner's sheet is built by `tools/image_sheet.py`. New areas are in `notes/images.json` with a phase (A-D).
- Several `_international` variants replace a word with a picture (crane game, derby, desert festival) and
  tr-TR already says MAKS. in the fishing MAX label: those can be copied like the skip button.
- Pierre's "High quality seeds" is the Billboard calendar picture (owner, 2026-12-06): there is no separate map
  sign.

## Phase A: small UI text cut from official variants (2026-12-06)
- `tools/image_text.py` is the engine and `tools/image_areas.py` holds the recipes, one `TextArea` per box.
  Text pixels are the pixels where the variants disagree. The background is the colour every variant shares (one
  value, or one per row for gradient buttons). Glyphs are split at empty columns and paired with the variant's
  word, so a mismatch is an error. Missing letters are built from pieces of others (`part`/`union`/`mirror`).
- Letters from another label are recoloured by palette rank, or by an ink/background blend on the gradient
  journal buttons. Season names use explicit column cuts (joined script) and clear only the ink, which keeps the
  snow and leaves.
- `make_textures.write_text_areas` writes `Text_<id>.png` plus one EditImage/ToArea entry per box, including the
  4 ControllerMaps copies (288 px apart). A word that leaves its box raises "does not fit". Such areas carry
  `owner=(alternatives)` and are left out of the pack.
- The mail NEW marker is copied from the wordless fr-FR "!", the same way as the skip button.
- Pending owner choice: journal DONE (VALMIS 21 px in 19 px; OK / VALMIS) and options SET (MUUDA 22 px in 17 px;
  SEA / MUUDA / SET). Previews: `tools/image_review.py` -> `~/sdvet/work/export/images/phase-a.html`.
- The health H becomes T (tervis, owner's choice). No variant has a T, so it is a `DrawnArea`: a pixel pattern in
  colours picked from the H itself, in all three sizes. The gold coin keeps its G (owner: it matches the gold
  sign "g" in the texts), so it has no patch.
- Help Wanted is the owner's "Otsitakse Abilist" (title case like the English); no variant has a capital O, so it is
  the it-IT C plus its mirror image.
- Owner decisions on all image rows: `~/sdvet/work/images/decisions.json` (outside git), shown by
  `tools/image_sheet.py` as "owner decided".
- ControllerMaps tr-TR redraws the hint frames, so tr-TR is left out of that asset's frame languages.
