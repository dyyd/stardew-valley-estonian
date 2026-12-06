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
- Not every sign has variants: e.g. Pierre's "High quality seeds" map sign was not found among the localized
  tilesheets (only the Billboard calendar picture has one), so it needs a manual look.
