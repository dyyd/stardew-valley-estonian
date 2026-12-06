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
