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
- Journal DONE is VALMIS (owner). Six letters with 1 px gaps need 21 px: the whole inside of the button, so V
  and S sit against its frame (the owner preferred this to a 19 px layout with L and M touching). The colours are
  measured in the 19 px letter area (`TextArea.bg_box`). The M is tr's 4 px M redrawn from its own ink pixels: two
  solid stems and a one-pixel V up to a peak beside the right stem (tr breaks its left stem with a shaded pixel).
- Options SET is SEA (owner). pt's A is a row shorter than en's S and E, so the A is built from en's E (stems, bars)
  with the S's shaded corner.
- Calendar K (kolmapäev): hu's K reaches only the second row with its arm and reads as a lowercase k; its lower
  leg is mirrored up as the arm. No other variant of the Billboard draws a capital K.
- Season names: fr's Hiver gives a dotless i and a round-bottomed v (too close to u), so v and i come from es's
  Invierno, a from es's Primav. (the old a was de's o closed with an m stem), T and l from hu's Tél. Suvi uses
  en's one empty column between letters and sits centred (owner approved); the white birds move to the ends of the box (fr, pt
  and hu move them too, `TextArea.moves`). `TextArea.options` shows other placements on the review sheet.
- Review sheet: `tools/image_review.py --before <copy of the old images/phase-a folder>` shows the previous render
  next to each changed area -> `~/sdvet/work/export/images/phase-a.html`.
- The health H becomes T (tervis, owner's choice). No variant has a T, so it is a `DrawnArea`: a pixel pattern in
  colours picked from the H itself, in all three sizes. The gold coin keeps its G (owner: it matches the gold
  sign "g" in the texts), so it has no patch.
- Help Wanted is the owner's "Otsitakse abilist" (normal Estonian capitalisation; both a's are en's from "Wanted");
  no variant has a capital O, so it is the it-IT C plus its mirror image.
- Owner decisions on all image rows: `~/sdvet/work/images/decisions.json` (outside git), shown by
  `tools/image_sheet.py` as "owner decided".
- ControllerMaps tr-TR redraws the hint frames, so tr-TR is left out of that asset's frame languages.

## Phase B: bundle notes and the Joja form (2026-12-07)
- Only owner-decided areas are shipped; each later phase has its own recipe module (`tools/image_areas_b.py`, ...)
  appended to `image_areas.AREAS`.
- Joja form Minecarts is "Rööpakärud": the owner wrote RÖÖPAKÄRUD, drawn in sentence case like the form's other
  lines (owner rule: all caps only where the original is). One-colour font, 2 px letter gaps: R is en's P with
  hu's k leg, ö and p from tr's Köprü, k is hu's with a 2-row taller stem, ä is en's a with tr's ö dots.
  `TextArea.left` left-aligns a line; `TextArea.leader` clears the dotted leader (frame: every variant draws it)
  and redraws it every 3rd column from the price back to 4 columns after the word.
- Undecided areas: `tools/image_candidates.py <phase>` renders candidates automatically (letters harvested per
  line from every variant with a transcription, plus same-font lines of the asset; accents borrowed; missing
  letters as red boxes; no render when over 40 % is missing) into `~/sdvet/images/previews/<phase>/index.html`,
  next to before/after of the shipped areas. Never shipped.

## Phase C: map signs (2026-12-07)
- `tools/image_areas_c.py`. Seasonal tilesheets get one area per season, and each season's letters come from that
  season's variants.
- TICKETS -> PILETID: en's T, I, E, and fr's L. No variant has a P or a D, so P is fr's B bowl on a bare stem,
  and D is fr's B with its straight rows repeated over the waist. The sign is mostly letter fill, so the background
  is set by a pixel (`bg_at`). Winter's fr variant draws the outline lighter than en, so `remap` swaps the colour.
- MOVIES -> KINO: ru's К (the same serif face, one row higher), hu's I and O, it's N, centred like ru's КИНО.
  `clear="plate"` sets the whole box to the plate colour, because variants share stroke pixels at the same places.
- SEWER -> RENTSEL (no text in winter): engraved letters touch through their bevel. `Src.by_ink` cuts at the
  ink's empty columns, and `Src.plain` reads the plate directly. R, E, S come from en, N from it (plus W's bevel
  column), T from pt, L from tr. The word is 29 px, the whole inside of the plate, like hu's CSATORNA.
- RR -> RT: only the right R changes. The T is drawn in the R's own colours (opaque `DrawnArea`); no variant
  has one.
- CHALLENGE -> VÄLJAKUTSE: en draws only C H A L E N G. The other letters are drawn as 3 px strokes in en's
  two colours, with A, L and E copied as en draws them. The word is 39 px, one column wider than CHALLENGE on
  each side.
- These are owner-decided but do not fit, so they go back to the owner with samples (`NOT_FITTING`):
  - Trout Derby FORELLI- / VÕISTLUS needs about 60 px of bold letters on a 45 px board.
  - FLU -> KÖHA needs 15 px where the poster has 12.
- Automatic candidates do poorly on map signs. Many signs need letters that no variant draws, and some sheets
  have no Latin variants. Rows the renderer cannot draw show every official variant instead, so the owner sees
  the font and the room.

## Phase D: banners, minigames, posters (2026-12-07)
- `tools/image_areas_d.py`.
- SUCCESS -> TUBLI!: the letters sit over the banner's horizon line, so only the two letter colours count as text
  (`inks` with `clear="inks"`). Cleared pixels take their row's colour (`banded`), so the horizon closes up. The
  letters are cut at the ink's empty columns (`by_ink`): T from es, U from en, B from tr, L from de, I from hu.
  The "!" is hu's I with its stem cut above the last two rows.
- The Miracle at Coldstar Ranch -> Ime / Coldstari / rantšos: Movies has only a ru-RU variant, so variants
  can't be compared to find the text. Instead, every pixel of the three letter colours is text (`plain`), and
  single-pixel stars stay (`keep_specks`). en's sparkle i-dot stays as a star (`moves` in place). Lines go on
  `lines`. All letters come from en: I is T's stem with its foot serif on top, m is n with a second arch, i
  gets a square dot, and š is s with a caron drawn in the face colour.
- These are owner-decided but do not fit or cannot be built from the poster's own letters, so they go back to
  the owner (`NOT_FITTING`, samples on the review page):
  - Prairie King bubble: line 1 is 29 px in 28, and the umlaut rows need 27 rows in 26.
  - VALLANDATUD: about 41 px on a 38 px sticker.
  - Seed poster: KVALITEETSED is about 50 px on about 36 px.
  - Zuzu City Express: LINNA EKSPRESS is 14 letters where ZUZU CITY's 9 fill the poster (shipped in phase E as
    three lines, see below).
  - Exploring Our Vibrant World: 16 letters where 13 fill the title.
  - It Howls in the Rain: U, B, V, M and K are not in the title.
- Kept unchanged by owner decision (no patch): MAX, the Movies sound effect (POP!), and the G coin letters.

## Phase E: everything not shipped yet (2026-12-07)
- Owner request: one phase for every area that is not shipped, instead of leftovers in B, C and D. In
  `notes/images.json` every `todo` entry is phase E with `old_phase`; shipped areas keep A-D. Transcriptions keep
  their old phase; `image_candidates.e_rows` picks the E rows: all undecided text rows of B-D plus the decided
  ones that don't fit (`image_areas_e.DECIDED_NOT_FITTING`, the owner's text first, then
  `EXTRA_ALTERNATIVES` and the transcription's alternatives).
- Review page: `uv run python tools/image_candidates.py E` -> `~/sdvet/images/previews/E/index.html` (+
  `report.json`), grouped by image, every candidate marked fits / does not fit and with how its letters were made.
  Its first section shows the shipped changes of the phase (before/after).
- Letters, in order: cut from the area's variants (as before); a game font when the area is lettered in one;
  derived from the area's own letters; drawn new in the area's style. No more "no automatic render".
- Game fonts (`tools/game_fonts.py`, owner idea): SmallFont and SpriteFont1 are 2x / 3x pixel art in their atlas
  and are scaled to 1x; SpriteText (font_bold) is 1x. š ž come from `make_glyphs` (the Font Smasher shapes),
  ä ö ü õ are the fonts' own. An area is in a font when the English words are found in it exactly (every pixel
  of the word in one colour, the rest of its box not): `find_word`. Its labels are then cleared and the Estonian
  set in the font at the same place, wrapped onto as many rows (ControllerMaps wraps "Move Cursor / In Menu").
  A word whose letters are kerned differently is not found; a row holding at least half of the line is still
  used and the missing word cleared by its width. tinyFont is smooth art and is not used.
- Built letters (`tools/glyph_build.py`): accents borrowed from a letter that has one, else dots / tilde / caron
  drawn in the letters' stroke one stroke above; F, L, the hyphen from E, I from T's stem, P from R or B. The
  rest is a 5x7 skeleton scaled to the line's capital height, x-height and letter width, stroked as thick as its
  vertical and horizontal strokes, with the outline the line has; `StyleModel` colours each pixel by how far it is
  from the letter's edge in the four directions (outline, shade, highlight, fill), learnt from the line's letters.
  Drawn lowercase looks heavier than the art at small sizes: candidates only.
- Hand recipes (`tools/image_areas_e.py`, rendered instead of the automatic candidates):
  - PURCHASE -> OSTA (owner tip): O from it-IT (COMPRA), S and A from en, T from tr-TR (SATIN AL), cut at the
    ink's empty columns and set without a gap like en.
  - FLU -> KÖHA: H is ru's Н, O es's, A fr's; K is ru's Н without the right half of its bar, Ö is es's O with its
    own corner pixels moved up a row as the dots. Four 3 px letters fit the 12 px paper only with no gaps.
  - Zuzu poster ZUZU / LINNA / EKSPRESS (owner's three lines, 2026-12-07) fits and SHIPS (`image_areas_e.AREAS`):
    letters read off the poster (`plain`, the face, outline and shade colours), each cut 2 columns either side of
    its face and set 2 columns into the one before. Z U I E S P R from en, K and A from ru-RU; L is en's E stem and
    serif above its bottom bar; N is en's H with its bar replaced by a 1 px diagonal (like Z's). ZUZU (42 px) fits
    between the flowers, which stay in place (`moves`).
- Honest state of the automatic candidates: checked by eye, 54 of the 93 rows give an unusable render
  (`image_areas_e.UNUSABLE`): where variants redraw the background (posters, signs, the fishing panels) the clear
  takes art for text, and big hand-lettered titles come out as blobs. The page marks those and shows the official
  variants; they need hand recipes. The usable ones are mostly the game-font areas (ControllerMaps, the Joja form
  lines in SmallFont), small single letters and simple labels.

## Reproducible rebuilds, fingerprints and release review (issue #81, 2026-12-08)
- Every packaged image is rebuilt on every packaging run from its clean base plus its recipe: `tools/make_textures.py`
  empties its output first, `sdvet.build` runs it before every build (`build.prepare_textures`), and a release always
  builds fresh or checks a reused pack's images. Nothing from an earlier run ships again.
- The 32 in-pack cards (59 regions, also the winter KINO sign that has no card) have clean bases in
  `tools/image_clean_inpack.py`. Text areas: the English letters removed exactly as the shipped recipe cleared them,
  with the decorations kept in place (birds, flowers, stars, leaf and snow dots); the recipe moves decorations itself
  (`TextArea.moves` lifts them off the clean base). Title buttons: `make_textures`' own label clearing. Drawn letters
  (health T, railroad T, desert festival sign) and the official-variant copies (intro sign, skip button, mail marker)
  overwrite their whole box, so their base is a `Vote` of the variants, for a later text only. All shipped areas
  now draw on the clean base (`on_clean`), and the rebuild gives the shipped pixels exactly: all 52 PNGs were
  byte-identical before and after. 14 bases are marked uncertain ("Needs a closer look"); the owner reviews them.
- Fingerprint = `update_check.pixel_hash` of the decoded RGBA pixels and size, per piece: an `EditImage` patch
  (`<target>@x,y,w,h`), a card region of a whole-sheet `Load` (title buttons), or `LanguageButton`. Approved ones are
  in `data/translations/image-fingerprints.json` (seeded with what shipped before #81), with what each was built from:
  `recipe`, `engine`, `fonts` and `source` (the target sheet and its variants). `make_textures` writes the built ones
  to `pack_assets/fingerprints.json` and fails on any difference, naming the cause (recipe, font, game art checked
  against `source-hashes.json`, rendering code, or unknown). `--allow-changed` / `--allow-changed-images`: local
  testing only.
- The Images tab: a shipped card whose rebuild differs is "WIP" with the cause and an "Approve this rebuild" button.
  Approving or picking stores the fingerprint: the packaged pieces, or the picked E2 render's own fingerprints
  (`report.json` options carry `fingerprints` at 1x).
- Releases write `data/releases/images-<version>.json` (hashes only: commit it) and print the comparison with the
  previous one (new, changed, game art changed upstream, removed, unchanged). They refuse while a new or changed area
  isn't approved. The release PNGs are kept in `<images>/releases/<version>/` so the Images tab's "Since last release"
  filter can show the previous image next to the new one; otherwise it shows the fingerprints and the current image.
  `python -m sdvet.image_release compare` runs the comparison without releasing.

## Picks and fingerprints in the DB, pruning old renders (issue #83, 2026-12-08)
- The Images tab wrote image-fingerprints.json into the checkout on every pick, which left the VM's checkout dirty.
  The DB is now the source of truth: table `image_fingerprints` (one row per piece, the file's fields, `approved_by`
  for `by`), next to the picks in `image_feedback` (only the newest decision of a card counts; earlier picks are
  closed "superseded by approve"). `sdvet.export_translations` writes the file; `--check --db` reports drift.
  `python -m sdvet.image_fingerprints import` merges a checkout's committed file (`git show HEAD:`) with its working
  tree (newer `approved` date wins) and loads the result; keys already in the DB keep the DB's record.
- Superseded options (`review.images.mark_superseded`): an option on an older page than the newest page with a render
  of that source area (`PAGE_ORDER`; a page not in it is never superseded), or an option of a picked / E2-approved /
  in-pack card that is not the picked, approved or shipped one. Hidden in the tab unless "Include old rounds".
- `sdvet.images_prune` keeps: the whole clean page and `<images>/clean/<region>[~alt].png` of every inventory or
  clean-page region; every non-option image of a card's current round; every option not superseded; the latest
  pick; the page files of every page that keeps an image. Everything else under the page folders and `<images>`
  (except crops/, tx/, releases/, archive/) is moved to `<images>/archive/<date>/` with a manifest. After a prune,
  "Include old rounds" shows the archived options as missing images.

## Owner change requests: restarted cards and leftover pixels (2026-12-08)
- Restarted cards (owner: clear the alternatives made so far, new clean base, new alternatives): the Prairie King
  stick letters (ControllerMaps, 4 copies), crane game CREDITS and TIME, the level-up banner, the Joja form header
  and signature line, the vault PURCHASE button, the SHLORP sound effect (2 copies). `tools/image_superseded.py`
  lists them: every option of theirs on the older pages (E, D, C, B, phase-a) is superseded (the same
  `mark_superseded` as above: hidden unless "Include old rounds", archived by `sdvet.images_prune`), those pages never
  count as the card's current round, the card is flagged, and the E page leaves them out. Nothing is deleted. Their clean bases are in `image_clean_cursors.RESTART_RECIPES`
  and `image_clean_movies`, the new alternatives in `tools/image_e2_restart.py`.
  - Crane game: `CraneGame_international.png` does draw a coin stack and a clock (a diff must compare RGB, not only
    alpha). The "(icon)" option copies them; KREDIIT, MÜNDID and AEG are set in en's condensed face with K, N, Ü,
    A, G drawn in its strokes.
  - Level up: every variant draws the two bars to its own word with gaps for its own descenders, so the clean base
    closes English's bars (right end mirrored from the left; uncertain).
  - Joja header: three faces. Tagline from en's letters with L, t, Õ drawn (Õ's O is a row short so its tilde
    clears the wordmark's j; an option puts "Õitse." after the j); title from en's SmallFont letters plus SmallFont
    itself; town from de-DE's face (en's has no k). Signature: K hu, o it, s (ş without cedilla), t, n tr, u = n
    turned half round, a d : en; the x and Morris stay.
  - SHLORP: owner rule keeps the drips, so only the letter rows are cleared and LIRTS hangs over the old drips.
- Leftover pixels (owner asked: leftovers or background?): all were leftovers of letters, now removed.
  - Desert festival sign: the variant vote kept zh-CN's character pixels; the base is the box made transparent.
    The shipped VÄLJAKUTSE clears its box itself, so its pixels do not change.
  - PILETID (4 seasons): outline pixels every variant's letters cover stayed on the plate; they become plate. The
    shipped spring, summer and fall signs change (fingerprints need owner approval); winter is unchanged.
  - Intro road sign: the vote kept STARDEW VALLEY and bits of the digits (most variants write the name). The base is
    the plain plate with its bottom dither continued; E2 renders the es-ES words on it (as es-ES, and "0,8 km"). The
    shipped image is still the es-ES copy.
  - Clinic FLU poster: it had no clean base (the cleared English left anti-alias pixels and the F's stem). New base:
    plain paper rows, the picture's top row voted. Renders: the approved NOHU, and NOHU, KÖHA, GRIPP in a 3x4 hand on
    the paper only. Four 3 px letters fill the 12 px paper only with no gaps, so the small letters touch.

## Lettering and text round (2026-12-08)
- Moved decorations: `image_text.render` lifts a `moves` decoration off the clean base only when the clean base still
  holds every pixel of that move's rect unchanged. Before, #82 cleared the English area unconditionally to lift them,
  which raised for the mystery poster (`clear="box"` over drawn frame pixels); the option errored, the page showed the
  bare clean base, and the card still counted as approved. That was the Müsteerium regression.
- Blank renders: an E2 option that errored or drew no letter bands is `blank` in `report.json`. A blank render never
  fits, is never "approved on E2" or "picked", has no Pick button, and the server refuses to save a pick of one. A
  pick whose render later comes out blank shows nothing and puts the card back to WIP with the reason.
- Replaced options: options are only ever appended (page files are by position, so picks stay valid). An option the
  owner asked to change is marked `superseded` in its recipe (`report.json` carries the reason; the Images tab calls
  it `replaced`). It folds into #84's `mark_superseded`: hidden unless "Include old rounds", "Pick anyway" there, and
  it no longer counts for status, for "approved on E2" or for the text mirrored into `phrases.json`. A pick of a
  replaced option does not settle the card: it goes back to WIP so the new options show.
- New drawn hands: slanted HIT words (`Slanted`, sheared cores with the outline redrawn), curved text along a sticker
  (`Curved`), a small Qi-coin hand cut from the es-ES coin label plus English Q and i, a wide round D for the fair
  shop, and the strength-game hand (English narrow letters plus drawn U, V, A, M).
- In-pack glyph fixes change these fingerprints and wait for owner approval: the gamepad MENÜÜ hints (4 regions), the
  fall season name decorations, the Ü in the Cursors hint, and the M in VALMIS.
- Joja tagline: every Joja image now offers the agreed "Liitu. Õitse." (owner); the longer and earlier texts are
  replaced (`JOJA_TAGLINE`) on the movie theatre board, the townInterior poster and the town boards. The game text
  is the consistency work's (the DB is not edited here).
- "Approved on E2" marks the approved option by its page file: two areas of one region (anchors `r-<region>` and
  `r-<region>-2`) used to overwrite each other's index, so the wrong render was marked.

## Owner picks that ship (2026-12-09)
- A pick in the Images tab stores fingerprints, but only a recipe in git ships it. `tools/image_picks.py` `PICKS` is
  that recipe for the E2 renders: per card, each source area it covers (the seasonal sheets, the four controllers)
  with its E2 recipe and the picked option (position in `Recipe.options`, which are only appended, plus its text,
  checked at build time). `make_textures.write_picks` renders each one from the clean base plus the E2 recipe on
  every run, exactly as the E2 page does (`image_e2.render_option`; a game-font area `render_auto`, its English from
  `image_areas_e`), one `Pick_<region>.png` EditImage patch per box (`TextArea.boxes()`, the keys the pick stored).
  No render is copied from a page; a pick whose option errors, is blank, keeps the English, was replaced or has no
  clean base stops the build.
- `review.images.recipe_patches` (card status), `images_sync` (the shipped words) and `image_fingerprints`
  (`recipe_module` `image_picks`, its recipe hash also covers the E2 group and clean-base modules) know the picks.
- First round: 38 cards of the 2026-12-08/09 picks, every piece matching its stored fingerprint. Left out: cards with
  an open change request; picks of an older page (B, E: `image_candidates` renders with no E2 recipe that gives
  their pixels, or no clean base) and E2-report approvals with no stored fingerprint, which need a pick of an E2
  render first.

## Owner requests of 2026-12-09 (Images tab)
- Every request keeps the earlier options (marked `superseded`, rendered as before) and appends new ones, so the
  file names `r-<region>.o<hash>[_N].png` of existing picks do not change. The only old files whose pixels change
  are the two LIRTS renders on the Movies sheet: their clean base lost the drips (below).
- Drips (Movies, the "SHLORP" board): en's letters drip pale pixels 1-4 rows under the baseline; the clean base
  now clears them (`Hole` + `Fill ... holes_only`), and the new LIRTS options (`lirts_dripping`) hang a drip under
  each Estonian letter. The row of the owner's earlier LIRTS pick had been resolved by the pick itself: the drips
  were never done.
- Hand-drawn pieces added: a 4 px N for the coop sign whose diagonal starts at the top left, a tiny lowercase hand
  for the Qi coin sign (`TinyHand`; the Q and the i after it stay en's), and a condensed 8-row caps hand for the
  three-line derby board (no variant draws G, S or V in that lettering). The full "osta Qi Münte" does not fit
  even in the tiny hand; the options that fit are the shorter ones.
- Centring: `TextArea.centre` is the middle of the text and `left = round(centre - width / 2)` (banker's rounding),
  so a plate centred on x = 208.5 lands the text on 201, not 200.
- Joja tagline "Liitu. Õitse." around the j: a wide `space` plus a per-option `room` that leaves out the j's tail
  (jojacorps, the movie-theatre sheet and the minigame panel).
- Cards that were fixed by earlier rounds (#86, #88) and only needed checking: the desert festival sign box (its
  clean base is the fully transparent box), the intro sign (only the art every variant draws is left), the MENÜÜ
  hints (the Ü gets one more row, approved as a rebuild) and the blank Müsteerium render (the #82 regression).
- Fishing help: both the PC card and the mobile card already carry the owner's "Vajuta" wording; `sdvet.consistency`
  has no image-text finding for them.

## Clean bases for the last eight cards (2026-12-09)
- The Images tab's `clean_missing` listed eight non-keep cards without a clean base: the two SALE tags (one with a
  copy 64 px right), the bathhouse door sign, the lit T button (four seasons) and four single-letter jugs. They now
  have `image_clean` recipes (`image_clean_interior`, `image_clean_town`) and E2 recipes (`image_e2_interior`,
  `image_e2_town`), and nothing shipped changed (`make_textures --db`: every piece still matches).
- The old page-E renders of the two SALE tags cannot be reproduced: the automatic cut put the three letters at the
  plate's left edge over its frame and left a stray bar. The E2 options draw ALE in en's own A, L and E on the clean
  plate, centred either way round (9 px of letters on 14).
- Letters: K for both goat-milk jugs is tr-TR's K (the large jug's stem shares en's G column, so its base clears that
  column too); the two milk jugs get a hand-drawn four-row P in the jug's own letter colours (no variant draws one);
  N for the bathhouse is hu-HU's N; P on the T button is tr-TR's B without its bowl (glyph_build.derive).
- The Milk jug's column shading under the M is the variants' majority (flagged `uncertain` on the clean page).

## The movie poster title gets a clean base (2026-12-09)
- `LooseSprites/Movies@34,805,55,18` (the Exploring Our Vibrant World title) cleared its plate per render
  (`Recipe.clean=False`), so a pick of one of its options could not ship (`image_picks` needs a clean base). It now has
  an `image_clean` recipe doing the same thing (the plate's inside loses its dark and grey pixels; the frame has the
  letters' dark but lies outside the box), so every existing option renders byte-identical and the stored pick
  (position and text) is unchanged. `sync-picks` then stores the card.
