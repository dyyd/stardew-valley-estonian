# Stardew Valley in Estonian (Eesti keel)

**English** · [Eesti keeles](README.et.md)

An Estonian (`et`) language pack for **Stardew Valley 1.6** on PC (Steam), built as a
[Content Patcher](https://www.nexusmods.com/stardewvalley/mods/1915) content pack for
[SMAPI](https://smapi.io/). Most of the text is machine-assisted translation that is being
proofread by a person, worst lines first. Expect rough spots and please report them.

> Status: work in progress, not released yet. UI, items, quests, dialogue, cutscenes, mail and
> signs are translated; some text drawn into images is still English (see [Caveats](#caveats)).

## Progress

<!-- progress:start -->
| Layer | **Text** (15 860 lines) | **Images with text** (123 to translate) |
|---|---|---|
| **Translation** | | |
| Translated: Claude Opus 5.5 (ships in the pack) | `██████████` 98% | `██████████` 98% |
| Machine drafts (hints for the translator): TartuNLP + TranslateGemma (en/de/ru) | `██████████` 97% | n/a |
| **Automatic checks** | | |
| Hard checks: placeholders, glued case endings, font glyphs | `██████████` 98% | n/a |
| Second-opinion review: Grok 4.7 (lines reviewed) | `██████████` 100% (2% got a suggested change) | n/a |
| Meaning check: CometKiwi + back-translation (TartuNLP et→en) | `██████████` 98% | n/a |
| Naturalness score: EstLLM-8B | `██████████` 98% | n/a |
| **People** | | |
| Proofread by a person | `█░░░░░░░░░` 6% | `██████████` 98% |

Each row is counted on its own: the layers are independent, and the translation works from the game's English, German, Russian and French lines, with the machine drafts as optional hints.

<sub>Updated 2026-12-09 by `tools/progress.py`. A line counts as translated once the pack ships Estonian for it; proofread means a person read and approved it (in-game or in the review tool). An image counts once the pack ships the Estonian render the owner picked in the Images tab; 24 more images keep their English on purpose (brand names, logos). The image list is [data/translations/images.json](data/translations/images.json).</sub>
<!-- progress:end -->

## Installing

### Requirements

- Stardew Valley **1.6.15** or later (PC/Steam). Android and consoles can't load mods like this.
- **SMAPI 4.x**: <https://smapi.io/>
- **Content Patcher 2.9 or later**: <https://www.nexusmods.com/stardewvalley/mods/1915>
- Recommended: **Font Smasher** by ichortower: <https://www.nexusmods.com/stardewvalley/mods/38900>
  (source: <https://github.com/ichortower/FontSmasher>). It lets the pack add š, ž and Estonian
  punctuation („“ – …) to the game's fonts. Without it the pack still works and falls back to
  **sh/zh** spelling and plain `"`, `-` and `...`.

Stardew only offers its 12 built-in languages, so an extra language always needs a mod loader.
There is no way to play in Estonian from a plain, unmodded game.

### Steps

1. Install SMAPI with its installer. Then make Steam start the game through SMAPI: Steam Library →
   right-click **Stardew Valley** → **Properties** → **General** → **Launch Options**, paste
   (adjust the path if your library is elsewhere):
   ```
   "C:\Program Files (x86)\Steam\steamapps\common\Stardew Valley\StardewModdingAPI.exe" %command%
   ```
   On Linux/macOS the SMAPI installer explains the equivalent.
2. Unzip **Content Patcher** into the game's `Mods` folder, and **Font Smasher** too if you want
   š and ž (recommended).
3. Download `EestiKeel-<version>.zip` from this repo's
   [Releases page](https://github.com/dyyd/stardew-valley-estonian/releases) (pre-releases are
   marked as such) and unzip it into `Mods`, so you have `Mods/[CP] Eesti keel/` containing
   `manifest.json`, `content.json` and `LICENSE.md`. The `.sha256` file next to the zip lets you
   check the download.
4. Press **Play** in Steam. A black SMAPI console opens next to the game and should list
   `Eesti keel` and `Content Patcher` (and `Font Smasher`, if installed) among the loaded mods.
5. On the title screen, open the language menu (the globe button) and pick **EESTI**.

The game remembers the language you picked, so later launches start in Estonian straight away.
The launch option is still needed: it is what makes Steam start the game through SMAPI, and
without SMAPI no mods load, so EESTI disappears from the menu and the game falls back to a
built-in language. (Starting `StardewModdingAPI.exe` directly works too; the launch option just
lets you keep using Steam's Play button.)

To uninstall, delete `Mods/[CP] Eesti keel/`. Saves are not changed by the mod; switching the
language back to English is enough to play without it.

### Instructions for an AI agent installing this mod

Follow these steps exactly; stop and report instead of guessing if any check fails.

1. Find the game folder: the directory containing `Stardew Valley.exe` (Windows) or
   `StardewValley` (Linux/macOS). Default Windows path:
   `C:\Program Files (x86)\Steam\steamapps\common\Stardew Valley`.
2. Make sure no `Stardew Valley`, `StardewModdingAPI` or `StardewValley` process is running.
   Do not close a running game without asking the user.
3. Check SMAPI: `StardewModdingAPI.exe` (or `StardewModdingAPI` on Linux/macOS) exists in the game
   folder. If not, tell the user to install SMAPI from <https://smapi.io/>; its installer is
   interactive, so don't try to automate it.
4. Check Content Patcher: a folder under `Mods/` whose `manifest.json` has
   `"UniqueID": "Pathoschild.ContentPatcher"` and `Version` ≥ 2.9.0. If missing, tell the user to
   download it (Nexus requires a login).
   Optionally check Font Smasher the same way (`"UniqueID": "ichortower.FontSmasher"`). It is
   recommended but not required: without it the pack spells š/ž as sh/zh. If it is missing, tell the
   user it can be downloaded from <https://www.nexusmods.com/stardewvalley/mods/38900> (Nexus login)
   or built from <https://github.com/ichortower/FontSmasher>, and unzip it into `Mods/` if they want it.
5. Download the latest `EestiKeel-<version>.zip` from the
   [Releases page](https://github.com/dyyd/stardew-valley-estonian/releases), check it against the
   `.sha256` file next to it, and unzip it so its folder becomes `Mods/[CP] Eesti keel/`. If a folder with the same `UniqueID`
   (`sdvet.EestiKeel`) already exists, replace that folder. Leave other mods alone, and change
   nothing in the game folder outside `Mods/`.
6. Make Steam launch SMAPI. Preferred: tell the user to paste this into Steam → Stardew Valley →
   Properties → General → Launch Options, with `<game folder>` replaced by the path from step 1:
   ```
   "<game folder>\StardewModdingAPI.exe" %command%
   ```
   On Linux/macOS the value is `"<game folder>/StardewModdingAPI" %command%`.
   If you must edit it yourself: it is stored in `Steam/userdata/<accountid>/config/localconfig.vdf`
   as the key `LaunchOptions` inside the block `apps` → `413150` (Stardew Valley's app ID). VDF
   strings escape `"` and `\`, so with the default path the line reads:
   ```
   "LaunchOptions"		"\"C:\\Program Files (x86)\\Steam\\steamapps\\common\\Stardew Valley\\StardewModdingAPI.exe\" %command%"
   ```
   Steam rewrites this file on exit, so edit it only while Steam is fully closed, back it up first,
   and ask the user before shutting Steam down. If an `413150` block has no `LaunchOptions` key, add
   it; if the user already has other launch options, keep them after `%command%`.
7. Verify: after the user starts the game once, `SMAPI-latest.txt` in
   `%AppData%\StardewValley\ErrorLogs\` (Windows) or `~/.config/StardewValley/ErrorLogs/`
   (Linux/macOS) should contain `Eesti keel` in the loaded-mods list and no `ERROR` lines naming it.
8. Tell the user to pick **EESTI** in the title screen's language menu. This is needed only once;
   the game remembers the choice.

## Caveats

### Not translated (yet)

- **Text drawn into pictures**: the community board heading ("Help Wanted"), calendar weekday
  headings, the day-1 tutorial hints that slide in from the left, the journal's "NEW!" label,
  season names and a few other `LooseSprites/Cursors` pieces, Junimo bundle notes, the Joja form,
  Pierre's "High quality seeds" poster (a Billboard calendar picture), and signs painted into map tiles
  (the sewer plate, the "dog" fence).
- **Personal names stay English**: characters (Linus, Pierre) and the brands Joja and Qi. They take
  ordinary Estonian endings (Pierre'i). Places, businesses, festivals and titles are translated
  (Pelikanilinn, Tähepiisa kõrts, Munapüha, Võlur). "Stardew Valley" stays English. See
  [Names](#names).

### Deliberately "incorrect" Estonian

- **š, ž and Estonian punctuation need Font Smasher.** The game's own fonts can't draw š, ž, Š, Ž,
  „low-high“ quotes, the en dash or the ellipsis character (they show as a box). With
  [Font Smasher](https://www.nexusmods.com/stardewvalley/mods/38900) installed, the pack adds these
  glyphs to the fonts and shows real spelling: *Artišokk*, *Baklažaan*, „jutumärgid“, `12:00–24:00`.
  Without it, the pack switches automatically to:
  - the **sh/zh** spelling: *Artishokk* (artišokk), *Baklazhaan* (baklažaan), *Anshoovis* (anšoovis);
  - plain punctuation: `"`, `-` and `...` (shop hours read `12:00-24:00`).

  The translated lines use this real spelling and Estonian punctuation. Without Font Smasher the
  pack switches to the sh/zh spelling and plain punctuation on its own.
  A few words stay rephrased on purpose: a cutlass is *Piraadimõõk*, and one line says *üle võlli*
  instead of *kitšilik*. Marnie's Ranch is *Marnie karjatalu*.
  The added glyphs copy the vanilla letter style, so they look out of place next to font
  replacements such as Cobalt Sans, and mods that recolour the bold font leave them vanilla brown.
  Font Smasher's author expects it not to work with Font Settings.
- **Runtime names can't be inflected.** The game pastes names and items into sentences (your name,
  your farm, a random item), and Estonian would normally add a case ending. Those sentences are
  rephrased so the pasted word stays in its base form ("Mesi (X)", "sina ja X", "X talus"; menus and
  chat say *Talu "X"*), which can read a little stiff. The farm is always *talu* and the farmer
  *talunik*. The English "a/an" slots insert nothing.
- **Title-screen buttons** are built from letters cut out of the official translations' artwork.
  "Co-op" is **KOOS** because "Ühismäng" doesn't fit and the artwork has no H/M/G; the "Developed
  by" splash uses an upside-down *n* as the *u* in **Arendanud**.
- **Formats**: 24-hour clock (`06:00`), dates like `E 1.` (weekday letter + day), thousands
  separated by a space (`1 234 567`).
- **Register**: villagers speak to you informally (*sina*). A few lines use formal or plural *teie*
  on purpose (a business letter, someone addressing a couple or a crowd).

## Names

Personal names stay English and take ordinary Estonian endings, with an apostrophe before the
ending (Pierre'i, not Pierre i). The brands Joja and Qi stay English and inflect the same way.
"Stardew Valley" stays English. **junimo** is a species and is written in lowercase
(junimo, junimod); Junimo Kart keeps that name. Places, businesses, festivals and titles are
translated. The table is the nominative, so a page on the English wiki is easy to find.

### Places

| English | Estonian |
|---|---|
| Pelican Town | Pelikanilinn |
| Pelican Beach | Pelikanirand |
| Zuzu City | Zuzulinn |
| Calico Desert | Kirjukõrb |
| Calico Statue | Kirjukuju |
| Calico Pizza | Kirjupitsa |
| Calico Falls | Kirjukosk |
| Skull Cavern | Koljukoobas |
| Ginger Island | Ingverisaar |
| Cindersap Forest | Tuhamahla mets |
| Secret Woods | Salamets |
| Fern Islands | Sõnajalasaared |
| Ferngill Republic | Sõnajalamaa Vabariik |
| Gem Sea | Kalliskivimeri |
| Gotoro Empire | Gotoro keisririik |
| Grampleton | Gramplila |
| Prairie Island | Preeriasaar |
| Bluemire Hills | Sinisoo künkad |
| Willow Lane | Paju tänav |
| River Road | Jõe tee |
| Mountain Road | Mäe tee |
| Castle Village | Lossiküla |
| Basket Town | Korvilinn |
| Pine Mesa City | Männimäe |
| Point Drake | Pardineem |
| Minister Valley | Ministriorg |
| Fort Josa | Josa kindlus |
| Chestervale | Kesteriorg |
| Tanker Grove | Tankerisalu |
| Gunger St. | Gungeri tn |
| Witch's Hut | Nõiaonn |

### Businesses

| English | Estonian |
|---|---|
| Stardrop Saloon | Tähepiisa kõrts |
| Sandy's Oasis | Sandy oaas |
| Spa | Spaa |
| Bathhouse | Spaa |
| Qi's Casino | Qi klubi |
| Adventurer's Guild | Seiklejate gild |
| Marnie's Ranch | Marnie karjatalu |
| Pierre's General Store | Pierre'i pood |
| Marcello's Books | Marcello raamatupood |

JojaMart stays JojaMart. The saloon as a common noun is **kõrts**.

### Titles and other names

| English | Estonian |
|---|---|
| The Zuzu City Express | Zuzulinna ekspress |
| Professor Snail | Professor Tigu |
| Wizard | Võlur |
| Dwarf | Kääbus |
| Mr. Qi | härra Qi |
| Mr. Lewis | härra Lewis |
| Mr. Morris | härra Morris |
| Dr. Harvey | doktor Harvey |
| Queen of Sauce | Kastmekuninganna |
| Joja Corporation | Joja korporatsioon |
| JojaCorn | JojaMais |
| Jade | Jaad |
| Gourmand | Gurmaan |

Festivals are translated too: Egg Festival is Munapüha, Flower Dance is Lilletants, the Feast
of the Winter Star is Talvetähe pidu, and the rest follow the same way.
## How this repo is developed

### Pipeline

1. **Extract**: the game's text (unpacked from `Content/` with StardewXnbHack) goes into a local
   SQLite database, one row per string or per field of a `/`-separated record or cutscene line.
2. **Mask**: game codes (`@`, `%noun`, `{0}`, `$h`, `#$b#`, `^`, `[LocalizedText …]`, …) become
   `<x id="N"/>` placeholders so translators can't break them; each placeholder is marked as a
   runtime *insert* (no case endings allowed next to it) or a *structural* code.
3. **Translate** with several engines, using English, German, Russian (and French) as parallel
   sources:
   - **TartuNLP** (self-hosted Neurotõlge, `eng/ger/rus → est`) for first drafts,
   - **Claude** (Opus 5.5) as the main translator: batches of 30-40 rows with all sources, the
     machine drafts, glossary terms, placeholder meanings and neighbouring lines,
   - **TranslateGemma 12B** (local, llama.cpp) as an extra vote,
   - **Grok 4.7** as an independent second-opinion reviewer.
4. **Check**: every line must keep each placeholder exactly once, keep field separators, contain no
   case ending glued to a runtime slot, and use only characters the fonts can draw (`font_audit`):
   the full text (š ž „ “ ” … –) with the glyphs the pack adds for Font Smasher, the sh/zh fallback
   text with the vanilla fonts (`sdvet.textmode`).
5. **Consistency**: one Estonian form per term (`glossary_decisions.json`), checked across all rows.
6. **Review**: lines are queued worst-first: hard-check problems first, then by
   `(1 − confidence) × visibility`, where the confidence combines the quality signals (CometKiwi,
   back-translation chrF, SLOR, the EstLLM judge, engine agreement) as within-group percentiles, with the
   naturalness signals down-weighted on lines under four words. The owner's corrections are stored as
   reviewed text and are never overwritten by later machine passes; the scores only reorder the queue.
7. **Build**: a Content Patcher pack is generated from the database: `Data/AdditionalLanguages`
   registers `et`, every patch uses `"When": {"Language": "et"}`, and a few images (language button,
   title buttons, intro sign) are generated from vanilla artwork. Plain strings and event scripts are
   replaced as whole entries (Content Patcher can't edit one quoted segment of a script). Records made
   of separated fields (hats, quests, monsters, gift tastes, bundles, boots, the cooking channel, and
   the `^`-separated achievements) are shipped as Content Patcher `Fields` edits that set only the
   translated text fields. The pack doesn't ship vanilla numbers, item IDs or flags again, and other
   mods' edits to those fields are kept. The validator checks that each `Fields` index exists and is
   a text field.

### Ground rules

- **Never commit game content**: no unpacked assets, no string database, no translation batches
  (they contain the English source). `.gitignore` enforces the usual paths; check before pushing.
  The shipped Estonian is committed in `data/translations/` without any game text (see
  [Translations in git](#translations-in-git)).
- Style: simple, child-friendly spoken Estonian; translate the meaning, not the words; informal
  *sina*; real š/ž spelling and Estonian punctuation (the build makes the sh/zh fallback, and UI
  labels must fit their boxes in that longer spelling). See `prompts/style-et.md`.
- Tests: `uv run pytest`. Building needs a local copy of the game's unpacked content.
- [README.et.md](README.et.md) repeats the player-facing sections (intro, progress, installing,
  caveats, names, reporting problems, licence) in Estonian. Change both files together.

### Usage

Run from the repo root; the database and batches live outside the repo (`~/sdvet/work`).

**Where things live.** The master database is `~/sdvet/work/strings.db` on one always-on machine, which
also runs the proofreading tool (below) and backs the database up every night with `~/sdvet/snapshot.sh`.
GPU workers never write to the master: each takes a copy of a snapshot, runs its machine-translation or
scoring passes into that copy, and sends the resulting worker DB back, where `tools/merge_worker_db.py`
merges its drafts (run `snapshot.sh` first and try `--dry-run`).

**Game content.** The unpacked game content (StardewXnbHack output, JSON + PNG) is found without flags.
The build and every tool that reads game files (`sdvet.build`, `sdvet.release`, `sdvet.review.server`,
`tools/make_textures.py`, `make_glyphs.py`, `font_audit.py`, `progress.py`, `image_inventory.py`,
`image_review.py`, `preview_glyphs.py`) take, in order: `--content`, the `SDVET_CONTENT` environment
variable, or the first of `~/sdvet/content-unpacked`, `/mnt/c/Users/dyydt/Dev/sdvet/content-unpacked`,
`F:\sdvet\content-unpacked` (Windows) and the repo's `content/` that exists (`src/sdvet/paths.py`). If
none does, they stop with a message naming `SDVET_CONTENT`. Keep the content in `~/sdvet/content-unpacked`
or set `SDVET_CONTENT` once in your shell profile.

```
uv run pytest                                                    # tests (no game files needed)
uv run python -m sdvet.extract ~/sdvet/content-unpacked ~/sdvet/work/strings.db  # unpacked text -> database
uv run python tools/make_textures.py                            # images (generated, not committed)
uv run python tools/make_glyphs.py                              # š ž „ “ ” … – glyphs (generated, not committed)
uv run python tools/image_inventory.py                          # text areas in images: diff vs official variants -> ~/sdvet/work/images
uv run python tools/image_sheet.py                               # owner's comparison sheet (needs transcriptions.json) -> ~/sdvet/work/export/images
uv run python tools/image_review.py                             # generated image text: en / et / in-sheet review -> ~/sdvet/work/export/images/phase-a.html
uv run python tools/image_clean.py                              # phase E problem areas without their English text -> ~/sdvet/images/clean + previews/clean
uv run python tools/image_e2.py                                 # Estonian text on those clean bases, for review -> ~/sdvet/images/previews/E2
uv run python tools/phrases.py                                  # taglines and names (data/phrases.json) read the same in text and images
uv run python -m sdvet.build --groups ui,items,dialogue,events,mail,maps,other --out ~/sdvet/work/pack/"[CP] Eesti keel"
                                                                 # [--glyphs DIR] [--require-glyphs]
uv run python -m sdvet.confusables fonts [--write] [--render DIR]  # look-alike letters per font -> data/confusable_pairs.json
uv run python -m sdvet.confusables check                         # shipped words that read as data/confusable_words.txt
uv run python tools/progress.py --db ~/sdvet/work/strings.db     # refresh the progress table (both READMEs)
uv run python tools/merge_worker_db.py --from WORKER.db.gz --into ~/sdvet/work/strings.db --engines tartunlp,translategemma [--dry-run]
                                                                 # take a GPU worker's drafts (snapshot.sh first)
uv run python -m sdvet.review.server ~/sdvet/work/strings.db [--host 0.0.0.0] [--port 8770]  # proofreading tool
                                                                 # [--images DIR] [--pages DIR ...] [--textures FILE]: Images tab
uv run python -m sdvet.review.images export --open --url http://HOST:8770   # open image feedback per area (JSON)
uv run python tools/image_manifest.py                           # optional: manifest.json next to each phase page
```

Quality signals (issue #3), one GPU job at a time; each scorer resumes from its results file in
`~/sdvet/work/quality/` and only rescores lines whose text changed:

```
uv run python tools/quality_backtrans.py             # backtrans_chrf: TartuNLP et→en, chrF against the English
python tools/quality_cometkiwi.py                    # cometkiwi (env with unbabel-comet; gated HF model, `hf auth login`)
python tools/quality_slor.py                         # slor under EstLLM-8B base (env with llama-cpp-python, CUDA)
uv run python tools/quality_judge.py                 # judge: EstLLM-8B-Instruct via llama-server (optional)
uv run python tools/quality_queue.py                 # confidence for the review queue + report.md (outside the repo)
```

Each script's docstring lists its options; `data/glossary_decisions.json` is a snapshot of the
settled term decisions. The correction scripts (`tools/apply_*.py`, `fix_import_batches.py`,
`import_grok_review.py`) hold only logic: the corrections themselves quote translated game lines, so
they are JSON files in `~/sdvet/work/corrections/` (one per script, read via `--data`; format in
`src/sdvet/corrections.py`).

### Translations in git

The Estonian the pack ships is committed in `data/translations/` (issue #64), so anyone with their own copy of the
game can rebuild the same pack and keep improving it:

- `text/<asset>.json`: per shipped row its key, the Estonian (`et`), who made it (`source`: `claude-opus-5-5`,
  `owner-review`, `owner-feedback`, `grok-review-auto`, ...) and `en_hash`, a hash of the English line it translates;
  `untranslated` holds the hashes of the asset's other rows. No English or official-translation text.
- `images.json`: the image areas' texts, exported from the database's image rows (area → action, status, Estonian,
  source; `python -m sdvet.images_sync` first), without the English.
- `source-hashes.json`: pixel hashes of every image area the pack draws over (from the recipes in git) and of every
  region of every area in `images.json` (seasonal copies included), of those sheets with their official variants and
  of the font files, and the row count of every English asset (for `sdvet.update_check`). Any machine with the
  unpacked game (`--content`) writes the same file; `textures.json` is not needed.

**After every review round** the coordinator runs the export and commits the diff (git history is the changelog):

```
uv run python -m sdvet.export_translations          # master DB (read-only) -> data/translations/
uv run python -m sdvet.export_translations --check  # what CI runs: schema, only et/source/en_hash, canonical order
```

**Rebuilding from your own game files:**

```
uv run python -m sdvet.extract ~/sdvet/content-unpacked my.db
uv run python -m sdvet.import_translations my.db --report import-report.md
uv run python -m sdvet.build --db my.db --groups ui,items,dialogue,events,mail,maps,other --out "pack/[CP] Eesti keel"
```

With the same game version this gives a byte-identical pack. A row whose English changed since the export is imported
as **stale**: it is not shipped (the game shows English), the report lists it, and the review tool's "Stale import"
filter shows it with the old Estonian in its history until someone saves it.

**After a game update**, before anything else: `uv run python -m sdvet.update_check --content NEW_CONTENT --report
update.md` lists changed, removed and new lines and assets, and changed image areas, sheets and fonts. See
[notes/game-update-safety.md](notes/game-update-safety.md) for what each kind of change means.

**Full database backup.** The orphan branch `db-backup` (never merged into main) holds every candidate, review,
score and calibration label as sorted JSONL, with the English, the official translations and anything copied from
them stripped. Refresh it with `uv run python tools/backup_db_branch.py --push`; its README explains the restore.

### Proofreading outside the game

`sdvet.review.server` serves a page for reading and fixing the Estonian without playing to each line. It
runs next to the master database as a systemd user unit with `--host 0.0.0.0`, so any browser on the home
network opens it on port 8770; without `--host` it binds to 127.0.0.1 only, for a private copy.
It lists rows in game order (group → asset → entry; event lines in script order) or worst first, with
search (English or Estonian text, row id, key) and filters (group, character, not proofread yet, flagged by
a person, has a Grok suggestion, low score). Each line shows the English, the Estonian the pack ships (the build's own
`shipped_text`), German and Russian, the speaker, placeholders as chips such as `[player name]`, the
length limit, check problems, the Grok suggestion and any quality scores, next to its neighbouring lines.

Keys: `j`/`k` next/previous, `a` approve, `e` edit, `f` flag with a note, `g` use Grok's suggestion,
`Ctrl+Enter` save. Every save is checked first (each placeholder exactly once, no case ending glued to a
runtime slot, only characters the game fonts have, read from the game content (`--content` or as above); without it a known set of
forbidden characters is used; š ž „ “ ” … – are accepted when the glyph bundle exists, and the length limit
is counted on the sh/zh spelling). Saves are stored as reviewer `owner-review`: they count as proofread in
`tools/progress.py`, win over machine text, and the next build ships them. A flag only marks a line for
attention: the line keeps shipping its current Estonian and doesn't count as proofread until a person saves it again.
Identical lines (same English, codes aligned) are listed once with "×N" and a mark when the copies' Estonian
differs; a save applies to every ticked copy, each stored and checked as its own row. The "inconsistent" filter
shows what `python -m sdvet.consistency` reports (glossary terms, identical lines, recurring segments, leftover English names).

**Images tab** (`/images`, issue #73): one card per text-bearing image area of the inventory (`--images`, the folder
with `inventory.json`, `transcriptions.json`, `decisions.json` and `crops/`), with the copies of the same area
(seasons, controllers) and every render from the phase pages (`--pages`, default `<images>/previews`) side by side
at 4× nearest neighbour; click a picture to zoom. Each card has a status worked out from the sources, never by
hand: *in pack* (a shipped EditImage patch from `pack_assets/textures.json`, or the recipes without it),
*approved, not shipped*, *WIP / needs owner*, *deferred*, *keep English* or *not started*, with counts and filters
(status, sheet, phase, open feedback, search). The reviewer can approve a render (or the decided text), request
changes, keep English, defer or comment; every action is a row in the `image_feedback` table of the master
database, threaded per area with times. The database is the source of truth for decisions: the server imports
`decisions.json` at start and rewrites it after every approve or keep (keys and fields as before, a dated backup
first), so `image_sheet.py`, `image_candidates.py` and `image_e2.py` keep reading it. Image agents read the open
feedback with `python -m sdvet.review.images export --open` (`--url` of the running tool, or `--db` with the
database), answer with `reply AREA "text" --by NAME` and close items with `resolve ID --by NAME --note ...`.

Picks, approvals and the **approved image fingerprints** (issue #83) live in the database too: approving or picking
an image stores its fingerprints in the `image_fingerprints` table, and the server never writes a file in the
checkout. `sdvet.export_translations` writes `data/translations/image-fingerprints.json` from the database with the
text (commit it like the text export; `--check --db DB` fails when the committed files drift from the database), and
packaging keeps reading the committed file, so a machine without the database can still build. A database without
fingerprints is seeded from the committed file when the server starts; to load a checkout's file by hand (its
committed version merged with uncommitted approvals in the working tree, the newer approval winning):

```
uv run python -m sdvet.image_fingerprints import --db ~/sdvet/work/strings.db [--repo CHECKOUT] [--dry-run]
```

Options of an older round (phase page) than an area's newest one, and the unpicked options of an area that is
already picked, approved or in the pack, are hidden; "Include old rounds" shows them. `sdvet.images_prune` moves the
renders and pages nothing refers to any more (the same superseded options, dead pages, old copies of a page, stale
files) to `<images>/archive/<date>/`; it is a dry run unless `--apply` (`--delete` removes instead):

```
uv run python -m sdvet.images_prune --db ~/sdvet/work/strings.db [--images DIR] [--pages DIR ...] [--list] [--apply]
```

**Image texts in the database** (issue #76): the text of every image area is mirrored into the master database as a
read-only row of group `image` (asset = the sheet, key = the area id), so the consistency check, `tools/phrases.py
--db` and `tools/term_consistency.py` see it next to the game text. The image pipeline stays the source of truth:
the Estonian is what the shipped recipe draws (`tools/image_areas*.py`), else the approved, decided or proposed text,
and the status is the Images tab's. The server syncs the rows at start and after every Images-tab decision, the
release build before its consistency check, or by hand:

```
uv run python -m sdvet.images_sync --db ~/sdvet/work/strings.db [--images ~/sdvet/images] [--dry-run | --check]
```

In the review tool they are the "image" group, marked 🔒, with a link to the area in the Images tab; approve, edit,
revert and flag are refused for them (ask for the change in the Images tab). The build never makes a text patch from
them. Consistency findings on them say "image row": fix the text, or ask for a new render in the Images tab.

**Consistency tab** (`/consistency`): the same English should read the same everywhere. Besides whole identical
lines, `python -m sdvet.segments` looks inside rows: it splits each line at the dialogue separators (`#$b#`, `#$e#`,
`#`, `|`, `^`), line breaks and sentences, pairs each part with its Estonian only when both sides split the same way,
and groups the same English segment across all shipped rows and image texts (an image joins every group whose
English it contains; a slogan from an image is also found inside longer lines). A group whose Estonian differs is a
finding, ranked by category (image, ui, items, mail, maps, other). Characters' lines (dialogue, events, gift
reactions, TV) may vary by context, so groups among them are listed but not counted. Near duplicates (the same
English but for a number, or very similar English with clearly different Estonian, and similar images such as the
mouse and touch copies of a tutorial) are listed and ranked separately, and segments that recur three times or more
are offered as phrase candidates. The tab shows each group with its variants (the most common preselected), counts
and places; the owner picks the Estonian to use everywhere (text places are saved as the owner's edits with the
usual checks, image places get a change request in the Images tab), marks the group "OK to differ", or makes it a
canonical phrase. Decisions are stored in the database (`consistency_decisions`);
`python -m sdvet.segments export-decisions` writes accepted groups and new phrases to `data/` for git.

Decided phrases live in `data/phrases.json` (`decided`: who and when; `also_en`: other English of the same phrase).
`python -m sdvet.segments apply-phrases --db ...` applies them as reviewer `owner-decision` (a person: it wins over
machine text) and asks for image changes; run it after recording an owner decision there. `python -m
sdvet.consistency` writes `segments.txt`, `segments.tsv`, `near.tsv` and `phrase_candidates.tsv` next to its report
(outside the repo), `sdvet.build` prints the number of unexplained findings, and `sdvet.release build` refuses to
release while any are left (`--allow-inconsistent "<why>"` for an urgent fix).

### Releasing

Building the pack needs the unpacked game content, which never goes into the repo, so GitHub's runners
can't build it. Releases are built locally and uploaded as GitHub Release assets:

1. Commit and push, so the release tag points at the code that built it.
2. Build, from the repo root (`tools/release.py` is the same command):
   ```
   uv run python -m sdvet.release build 0.1.0-alpha.1
   ```
   It builds the pack fresh from `~/sdvet/work/strings.db` (or `--reuse <pack dir>`, refused if
   that build is older than the DB), writes the release manifest (Name "Eesti keel", the version,
   Content Patcher ≥ 2.9.0, Font Smasher as an optional dependency, `UpdateKeys` only if given with
   `--update-key`), adds
   `LICENSE-TRANSLATION.md` as `LICENSE.md`, zips `[CP] Eesti keel/` and validates the zip. Output in
   `dist/` (gitignored): `EestiKeel-<version>.zip`, `EestiKeel-<version>.sha256` and
   `release-notes-<version>.md` (progress table, install link, requirements, licence, caveats).
   The pack takes the glyph bundle from `src/sdvet/pack_assets/glyphs/` (`tools/make_glyphs.py`);
   without it the build warns and ships only the sh/zh text. Pass `--require-glyphs` to make that an
   error, which a release normally wants.
3. Publish: `gh release create v<version> dist/EestiKeel-<version>.zip
   dist/EestiKeel-<version>.sha256 --notes-file dist/release-notes-<version>.md`, with
   `--prerelease` for versions like `0.1.0-alpha.1`.
4. `.github/workflows/release-check.yml` then downloads the uploaded zip, checks the checksum and
   runs the same validator (`python -m sdvet.release validate <zip> --version <version>`, no game
   files needed), which catches a broken upload. `ci.yml` runs the tests on every push and pull
   request; tests that need game files skip themselves.

### Models used

| Task | Model | How it was used |
|---|---|---|
| First drafts | [TartuNLP](https://github.com/TartuNLP/translation-worker) Neurotõlge, model [synest-fully-modular](https://huggingface.co/tartuNLP/synest-fully-modular), self-hosted | English, German and Russian lines each translated to Estonian (three drafts per line); so far run on the UI and item names only (progress step 1) |
| Main translation | **Claude Opus 5.5** (Anthropic) | Picked over Sonnet 5.5 in an 80-line pilot. Translates every line in context (all source languages, the drafts, glossary, speaker, neighbouring lines) and writes the text that ships |
| Extra vote | [TranslateGemma 12B](https://huggingface.co/google/translategemma-12b-it) (Google), Q5_K_M via llama.cpp | One draft each from English, German and Russian, like TartuNLP on the UI and item names only so far; used to measure agreement and suggest item names, never shipped directly |
| Second-opinion review | **Grok 4.7** (xAI) | Reads Claude's output against the sources and flags wrong meanings, wrong terms and odd phrasing; flags go into the review queue |
| Meaning check (step 4) | [CometKiwi](https://huggingface.co/Unbabel/wmt22-cometkiwi-da), TartuNLP `est→eng` back-translation | Two signals for wrong, reversed or dropped meaning, run over every shipped line; they only reorder the review queue |
| Naturalness score (step 5) | [Llama-3.1-EstLLM-8B](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-0525) base (SLOR, Q8_0) and [Instruct](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-Instruct-1125) (few-shot 1–5 judge, Q6_K), TartuNLP/TalTech | "Does this sound Estonian" scores for every shipped line, down-weighted on lines under four words; they only reorder the review queue. Not calibrated against human ratings yet |
| Proofreading | The owner, a native speaker | In-game corrections; these override every machine output |

The pipeline code, build scripts and image generation were written with Claude Code (Claude
Opus 5.5). No model is shipped with the pack; they only produce text.

See [PLAN.md](PLAN.md) for the full plan and status, and [notes/](notes/) for research and open
to-dos.

## Related projects

Other fan translations that add a language Stardew doesn't ship. All of them use the same
mechanism as this pack: a Content Patcher entry in `Data/AdditionalLanguages` plus patches that
apply only for that language. They differ mainly in fonts and images:

- [Modding:Custom languages](https://stardewvalleywiki.com/Modding:Custom_languages) (official wiki
  how-to for the mechanism)
- [Vietnamese Translation 1.6](https://www.nexusmods.com/stardewvalley/mods/30379)
- [Arabic Translation and Support](https://www.nexusmods.com/stardewvalley/mods/54833), which also
  translates signs and graphics and handles right-to-left text
- [Bielarusizatar (Belarusian)](https://www.curseforge.com/stardewvalley/mods/bielarusizatar-stardew-valley-belarusian)
- [Stardew Valley - THAI](https://www.nexusmods.com/stardewvalley/mods/7052), which needs a separate
  font adjuster for Thai vowel marks
- [British English Localisation](https://www.nexusmods.com/stardewvalley/mods/20356), the same
  mechanism used for a variant of an existing language
- [Font Smasher](https://www.nexusmods.com/stardewvalley/mods/38900), a font framework that other
  mods use to replace or extend the game's fonts

## Reporting problems

Open an issue and describe what you saw and where (which menu, character, place or event).
Include the text as it appeared, in Estonian or still in English, and what you'd expect instead
if you have a suggestion. Screenshots help most, especially for untranslated text or pictures.

## Credits and licence

- **Code** (pipeline, tools, tests, build scripts, docs): [MIT](LICENSE).
- **Translation** (the Estonian text and images in the pack, and the translation data here): all
  rights reserved; you may use the pack to play and share links and screenshots, but re-uploading,
  modified versions and reuse in other mods need permission. See
  [LICENSE-TRANSLATION.md](LICENSE-TRANSLATION.md); ask by opening an issue.
- Stardew Valley and its content are © ConcernedApe. This project contains no game files, grants
  no rights to the game's content, and is an unofficial fan translation.
- [Font Smasher](https://github.com/ichortower/FontSmasher) by **ichortower** (MIT) draws the extra
  glyphs. The glyph sprites for š ž Š Ž „ “ ” … – are derived from Stardew Valley's fonts
  © ConcernedApe; they are generated locally from the game files and never committed.
