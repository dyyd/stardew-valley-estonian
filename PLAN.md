# Stardew Valley Estonian Translation Mod — Initial Plan

Updated 6 Dec 2026

## Goal and scope

Build a full Estonian (`et`) language for the Steam/PC version of Stardew Valley 1.6. It ships as a SMAPI + Content Patcher content pack, published openly on GitHub so other players can use it and report mistakes. Machine translation writes the first draft, and proofreaders work worst-first from a scored queue.

- **In scope:** all player-visible text (UI, items, dialogue, events, festivals, mail, TV, quests). A glossary of terms. A repeatable pipeline that can rerun when the game updates. A public repo with a way for players to report a bad line.
- **Out of scope for now:** Android/console, translating other mods, art with text baked into images (signs, title logo), and audio.
- **Decided:** names of characters, places and festivals stay in English for now. The pipeline is built for this project; it does not reuse the subtitle tooling.
- **Deferred:** coordinating several proofreaders. The review tool starts single-user; multi-editor workflow is revisited when there is more than one editor.

## How a custom language works in 1.6

Since 1.5.5 the game lets mods add a language: one entry in `Data/AdditionalLanguages` makes it appear in the language menu. Translated copies of each text asset are then loaded under that language code. The wiki's worked example is an Esperanto Content Patcher pack ([Modding:Custom languages](https://stardewvalleywiki.com/Modding:Custom_languages)).

- **Language entry:** a unique `ID`, `LanguageCode` (here `et`), the button texture for the language menu, `UseLatinFont`, and an optional `FontFile` when the game's fonts are not used. Translation file names must match `LanguageCode`.
- **Text assets:** each translated file is loaded with the language code suffix, e.g. `Strings/UI.et` and `Characters/Dialogue/Abigail.et`. If a key is missing, the game falls back to English, so the pack can ship partly done.
- **Delivery:** a Content Patcher pack. `Load`/`EditData` patches carry the translated JSON. `patch reload` in the SMAPI console reloads it with the game running, which suits in-game proofreading.
- **Grammatical gender:** Estonian has no grammatical gender, so most male/female text splits in the source can carry the same Estonian line.

**Fonts — deferred (27 Nov): use the default Latin font (`UseLatinFont: true`) and return to š/ž only if they show up in the translations.** Background from phase 0: The base Latin fonts (`SpriteFont1`, `SmallFont`, `tinyFont`) have õ ä ö ü but **not š ž Š Ž**. The game's own fr-FR, hu-HU, ru-RU and tr-TR font variants do have all of them. So the plan is to point the Estonian language at one of the game's own fonts rather than draw or ship one. The mod then distributes no font files, so there is no licence question. Two ways to try, in order:
1. `UseLatinFont: false` with `FontFile` set to the asset name of a font the game already has (the Russian BMFont is the one stored as `.fnt`), if `FontFile` accepts a game asset name.
2. A few lines of SMAPI C# that, for language `et`, load `Fonts/SpriteFont1.tr-TR` (or hu-HU) in place of `Fonts/SpriteFont1`, and the same for `SmallFont`/`tinyFont`.
The bold title font (`LooseSprites/font_bold`) has not been checked yet. `tinyFont` has no locale variants at all, so no borrowed font adds š/ž there. š and ž are rare in Estonian (loanwords: "šokolaad", "žürii"), so if one font lacks them, a rewrite rule that avoids those words is a fallback for short UI labels.

The wiki blocked automated reading, so the exact field names above come from search snippets and memory. Check them against the page before building.

## Source text inventory

The game's text is in its `Content` folder, packed as XNB. Phase 0 (27 Nov) unpacked Stardew 1.6.15 on Prometheus with StardewXnbHack 1.1.2: **181 English text assets, 13,656 strings, 208,699 words, of which about 175,000 words are translatable prose** (the rest is event-script commands and fixed record fields). The game ships 11 other languages; German exists for every string except 5. Unpacked files are in `C:\Users\dyydt\Dev\sdvet\content-unpacked`, the EN/DE/RU/FR text copy in `C:\Users\dyydt\Dev\sdvet\content-text`. (Those were the Phase 0 locations; see "Where things run now" below.)

| Group | Files | Strings | Translatable words |
| --- | ---: | ---: | ---: |
| UI and system | 22 | 4,416 | 29,417 |
| Items | 7 | 2,848 | 12,234 |
| NPC dialogue | 84 | 3,790 | 67,163 |
| Events and festivals | 53 | 1,000 | 39,935 |
| Mail, TV, quests | 5 | 487 | 14,429 |
| Maps and locations | 2 | 754 | 7,110 |
| Other | 8 | 361 | 4,781 |
| **Total** | **181** | **13,656** | **175,069** |

Structure found in the real files:
- **Event and festival scripts** are `/`-separated commands with the dialogue in quotes (`speak Abigail "…"`, `message "…"`). Only the quoted text is translated; commands stay byte-identical.
- **Record assets** (Monsters, hats, Boots, Bundles, NPCGiftTastes, Quests) are `/`-separated with display text in a fixed field; only that field is translated. Comparing with the German file shows which field it is.
- **Item names live in `Strings/*`** in 1.6; `Data/Objects` and similar only hold `[LocalizedText …]` references.

| Group | Main assets | What makes it hard |
| --- | --- | --- |
| UI and system | `Strings/UI`, `Strings/StringsFromCSFiles`, `Strings/1_6_Strings` | Fixed-width boxes and buttons; `{0}` format slots |
| Items and objects | `Strings/Objects`, `Data/Objects`, `Strings/BigCraftables`, `Data/CraftingRecipes` | Hundreds of short names; must match the glossary everywhere |
| NPC dialogue | `Characters/Dialogue/*`, `Data/ExtraDialogue`, `Strings/Characters` | Voice per character; portrait codes like `$h` `$s`; `#` breaks; `^` male/female splits |
| Events and festivals | `Data/Events/*`, `Data/Festivals/*` | Text sits inside event script commands; quotes and `/` separators must survive |
| Mail, TV, quests | `Data/mail`, `Data/TV/*`, `Data/Quests`, `Strings/SpecialOrderStrings` | Long prose; `%item` and `[...]` reward tokens |
| Maps and locations | `Strings/StringsFromMaps`, `Strings/Locations` | Signs and short location lines |

These codes must come back unchanged in every line (counts are English strings containing them): `@` farmer name (663), `{0}` slots (824), `$h`/`$s`/`$6` portraits and `$q`/`$r`/`$p`/`$d`/`$query` commands with arguments (3,357), `#$b#` page breaks (745), `#` separators (2,296), `^` gender or line split (439), `|` random variants (88), `[253]` and `[LocalizedText …]` tokens (266), `%item … %%` mail attachments (107), `%adj`/`%noun`/`%spouse` (part of 274 `%` uses; `%Abigail …` at the start is narration, not a code), `<` `=` `~` glyphs, and `\n`. `${guy^lady}$` (54) is an inline gender switch whose two words *are* translated. `*sniff*` style asides (420) are translated too. The pipeline masks codes as `<x id="N"/>` tags before translation and checks them after (`src/sdvet/mask.py`).

**Estonian-specific trap:** names inserted at runtime (`@`, NPC names in `{0}`) cannot take case endings, so `@-ile` style forms are impossible. Since names stay in English anyway, every engine is asked for sentences that keep inserted names in the nominative, or attach the name with a separate word (for example "talunik @").


## Translation pipeline

Every string becomes one row in a SQLite table keyed by `asset + key`. Each engine's output, each score and each review decision is stored against that row. The pack is built from the table, so a game update only re-translates the rows whose English changed.

1. **Extract.** Unpack `Content` with StardewXnbHack. Walk the text assets into rows: asset, key, English, the official German (and French, Russian, etc.) line for the same key, speaker (from the file name), and the max length where the UI box sets one.
2. **Mask.** Replace `@`, `%noun`, `{0}`, `$h`, `#`, `^` and event-script syntax with numbered placeholders like `⟨1⟩`. Event commands are split so only the quoted text is translated.
3. **Glossary first.** Translate item, skill, tool and UI terms once, as a list, and review it by hand before anything else. Names stay in English. Every later prompt gets the matching glossary entries.
4. **Translate with three engines, in this order:**

| # | Engine | Runs where | Sources it reads | Role |
| --- | --- | --- | --- | --- |
| 1 | TartuNLP (the Neurotõlge engine), `general` domain | Self-hosted on the RTX 3060 if phase 0 shows it matches the public API; otherwise the public API `api.tartunlp.ai/translation/v2` | English, German and Russian, as three separate requests (`eng→est`, `ger→est`, `rus→est`) | Primary drafts. Dedicated Estonian MT, strongest on grammar and inflection |
| 2 | **Claude** (Sonnet 5.5 or Opus 5.5, picked on a pilot), driven by T3 Code child tasks | Claude child tasks on Prometheus | English + German + Russian + French together, the glossary, the speaker note, the previous lines, and engine 1's three drafts | Context-aware second draft: fixes tone, keeps character voice, picks between or merges engine 1's drafts |
| 3 | Largest local model on the RTX 3060 (12 GB): **TranslateGemma 12B** at Q5_K_M/Q6_K GGUF | Local, llama.cpp | One source per prompt (its template allows one), so it runs `en→et`, `de→et` and `ru→et` | Independent third vote when 1 and 2 disagree |

   TartuNLP does not offer French; Claude is the only engine that reads French. TranslateGemma 12B is the largest translation model that fits: the 27B needs about 16 GB even at 4-bit. Exact GGUF file sizes still need checking on the repo pages.

   **Self-hosting TartuNLP.** It can be self-hosted. TartuNLP publishes the worker ([translation-worker](https://github.com/TartuNLP/translation-worker), MIT, image `ghcr.io/tartunlp/translation-worker`) and the REST front end ([translation-api](https://github.com/TartuNLP/translation-api), image `ghcr.io/tartunlp/translation-api`), linked by RabbitMQ. That is three containers on the GPU host, with the same `POST /v2` interface as the public API, so the pipeline only changes its base URL. The model that fits is [synest-fully-modular](https://huggingface.co/tartuNLP/synest-fully-modular): 6.5 GB, one encoder and decoder per language, covering `en/de/ru→et` and `et→en` (needed for back-translation). The larger `septilang` (11.5 GB) and `synest-models` (12.2 GB) would not fit. Which model the public API actually serves is not published, so phase 0 translates the same 200 lines both ways and compares. The model weights carry no stated licence (only the code is MIT). Before the public release, confirm with TartuNLP (`ping@tartunlp.ai`) that publishing text produced by their models is fine. GPU jobs (TartuNLP, TranslateGemma, the EstLLM scorers) run one after another, never together.

   **Driving Claude.** (Decided 5 Dec: Claude replaces Grok 4.7 via Cursor, which was blocked by a T3 Code bug.) Each batch, for example one NPC's dialogue file, becomes a T3 Code Claude child task running on Prometheus. The task reads a JSON batch file from the repo and writes a JSON result file next to it; the pipeline validates the placeholders and imports the result. The pipeline must retry failed batches and must not assume every task finishes; Claude usage limits can stop a run partway.
5. **Unmask and check.** Restore placeholders; reject any row where a placeholder is missing, duplicated or illegally reordered, then retry it.
6. **Score** every row (next section) and write it to the review queue.
7. **Build.** Generate the Content Patcher pack from approved rows, plus the best-scoring machine rows for the rest.

### Using German and other official translations as second sources

Every official translation is aligned to English by key, so German, French and Russian are exact parallel lines for every string. That is the clean case for multi-source translation; subtitles are not, because their cues do not line up. Three ways to use them, cheapest first:

- **Pivot drafts.** Translate the German and Russian lines into Estonian as well as the English one (TartuNLP `ger→est`/`rus→est`, TranslateGemma `de→et`/`ru→et`). German often picks the right sense of an ambiguous English word ("Bundle", "forage", "pass out"), and Estonian loanwords and compound structure sit closer to German. Russian is the third source: a language unrelated to the other two, so it disambiguates differently. The drafts are independent, so where they agree, confidence goes up.
- **Multi-source prompt.** Engine 2 gets English, German, Russian and French in one prompt and writes one Estonian line, following [Contextual Cues in Machine Translation](https://arxiv.org/abs/2503.07195) (2025). In that paper extra languages helped on some sets and hurt on others, so this is A/B tested on the 200 calibration lines before it is switched on everywhere.
- **Post-edit/merge.** Engine 2 also sees engine 1's `eng→est`, `ger→est` and `rus→est` drafts and is asked to pick or merge, not translate from scratch. That keeps Neurotõlge's grammar and adds the LLM's context.

Two cautions. The German line is itself a translation of the English, so a German error or a German-only joke can leak into Estonian; English stays the authoritative source. German also sometimes rewrites a line freely, so a big disagreement between the EN- and DE-based drafts sends the row to a person rather than being averaged away.

## Proofreading, worst first

Each row gets a confidence from 0 to 1 built from independent signals. The review queue is sorted by risk × how often a player sees the line, so the first hour of proofreading fixes the most visible mistakes.

| Signal | How it is computed | What it catches | Runs on |
| --- | --- | --- | --- |
| Hard checks (gate) | Placeholders intact, no English left, length within the UI limit, glossary terms used | Broken lines, overflowing buttons, wrong item names | CPU |
| Source agreement | chrF between the English-, German- and Russian-based drafts, and between engines 1, 2 and 3 | Ambiguous source, idioms, free German rewrites | CPU |
| Quality estimation | [CometKiwi](https://huggingface.co/Unbabel/wmt22-cometkiwi-da), English → Estonian, no reference needed | Wrong meaning, dropped content | GPU (0.5B model) |
| Back-translation | Estonian → English with TartuNLP (`est→eng`), compared to the source | Reversed meaning (the "helpless" → "helpful" type) | GPU (self-hosted) or API |
| Naturalness: log-prob | Length- and frequency-normalised log-probability (SLOR) of the Estonian line under the **base** model [Llama-3.1-EstLLM-8B-0525](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-0525) | Lines that are correct but unidiomatic | GPU, Q8_0 ≈ 8.5 GB |
| Naturalness: LLM judge | [Llama-3.1-EstLLM-8B-Instruct-1125](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-Instruct-1125) rates "how natural does this sound to a native speaker, 1–5" in Estonian, G-Eval style (expected value over the score-token probabilities) | Calques and translationese; tone that is off | GPU, Q6_K/Q8_0 ≈ 6.6–8.5 GB |
| Spelling and morphology | Unknown words from Vabamorf/EstNLTK or Hunspell `et_EE`, excluding glossary terms and names | Invented words, broken case endings | CPU |

A hard-check failure puts the row at the top no matter what else it scores. The GPU models run one at a time over the whole table, since only one fits in 12 GB at once.

**About CometKiwi and Estonian.** There is no Estonian fine-tune; the Hugging Face search for one returns nothing. Estonian *is* covered: the model card's language list (the languages of its InfoXLM encoder) includes Estonian, and the COMET README lists it too. As far as I know English–Estonian was also in the WMT 2018 human-judgement data that COMET models are trained on, but I have not verified that. Treat CometKiwi as one signal for meaning, not for fluency. Its licence is CC-BY-NC-SA; it is only run during the pipeline, not shipped, and the project is non-commercial, so that is fine for a public free mod.

**Naturalness ("does it sound Estonian").** EstLLM, from TartuNLP and TalTech, is the strongest Estonian model that fits on the card: Grammar-et 0.831 against 0.789 for Gemma-3-12B and 0.644 for EuroLLM-9B, and it beats EuroLLM-9B in a human arena ([EstLLM paper](https://arxiv.org/abs/2603.02041)). Neither it nor any other model has been evaluated on translationese, and no Estonian naturalness dataset exists, so both signals only mean something after calibration (below). Short strings such as item names give noisy scores, so the naturalness signals are weighted down for rows under about four words. Full model comparison: [notes/naturalness-judge.md](notes/naturalness-judge.md).

**Priority.** `priority = (1 − confidence) × visibility`. Visibility is set by group: UI, menus and item names highest (seen constantly), then main-NPC dialogue and heart events, then mail and TV, then rare lines.

**Calibrating the score.** Start by proofreading 200–300 rows picked at random, not by score, and rate each for "needed an edit" and "sounds natural 1–5". Mix in a few known-bad calques on purpose. Fit the signal weights to those labels with a small logistic regression, so confidence means "chance this line is fine". Normalise each signal within its string group first, because UI labels and dialogue score very differently. Re-fit after each 500 reviewed rows. The same sample shows where to set a cutoff below which lines can ship unreviewed.

**The review tool.** A small local web page over the SQLite table. One row at a time: English, the German line, the best Estonian candidate and the alternates side by side, the score and each signal's flag. Keys: accept, pick an alternate, edit, or flag for later. The glossary is editable from the same page, and a glossary change re-queues every row that uses the term.

**In-game pass.** After a group is approved, play through it with `patch reload`. A debug option prefixes machine-only rows with a short row ID, so a line that slipped through is easy to report back into the queue.

## Publishing and player feedback

- **Repo:** public on GitHub. It holds the pipeline code, the glossary and the generated Content Patcher pack. Releases attach a zip that installs into `Mods/`.
- **Reporting a bad line:** an issue template asks for the Estonian text as seen, where it appeared, and the suggested fix. With the debug option on, players can copy the row ID, which maps straight to `asset + key`.
- **Licences:** the pipeline's models are only used to produce text, not shipped. Things that are shipped need redistributable licences: the pack itself, and a font if one is needed.
- **Nexus:** not until a release has been played through and tested. GitHub only until then.

## Phase 0 status (27 Nov 2026)

| Item | State |
| --- | --- |
| Game text unpacked and counted | Done: 181 assets, 13,656 strings, ~175k translatable words (StardewXnbHack 1.1.2, run in a throwaway copy of the game folder) |
| SMAPI + Content Patcher | Installed on Prometheus: SMAPI 4.5.2, Content Patcher 2.9.1 |
| Fonts | š/ž deferred. Smoke test passed: a stub `et` language with `UseLatinFont: true` shows in the language menu (page 2) and renders õ ä ö ü correctly (screenshots in `C:\Users\dyydt\Dev\sdvet\font-test\`) |
| Pack structure | Decided by the smoke test: `EditData` on `Data/AdditionalLanguages` (Id, `LanguageCode: et`, `ButtonTexture`, `UseLatinFont`), then `EditData` on the **base** assets (`Strings/UI`, …) with `"When": {"Language": "et"}`. Patching `Strings/UI.et` does nothing: the game never requests it. Unpatched keys fall back to English. Some character-creation labels (Name, Farm Name, Skin, Hair) come from a different asset than `Strings/UI` — find it when building the pack. A proper button texture ("EESTI") is still needed |
| Project code | In WSL `~/sdvet/repo` on Prometheus (Python 3.12, uv); masking, TartuNLP client, SQLite store, review web tool; 30 tests |
| Text extractor | Done: `python -m sdvet.extract` → `~/sdvet/work/strings.db`, 15,770 rows, 174,858 words (ui 27,167 · items 15,651 · dialogue 67,460 · events 39,957 · mail 15,650 · maps 7,403 · other 1,570). German missing for 91 event rows in 5 scripts whose German structure differs; Russian aligned everywhere. 69 tests |
| Masking on real text | Done: special-order tokens `{Crop:Text}` masked as inserts; `%revealtaste:…`, `%noturn`, `%fork` structural; `Data/Achievements` split as `^` records. Only real percentages, `%Name` narration and `$ ` text remain unmasked (86 rows). 15,809 rows, 76 tests |
| Phase 1: TartuNLP drafts (ui + items) | **Done** (27 Nov). 7,310 rows, 21,923 drafts (eng/ger/rus), ~5.2 req/s, ~63 min. 224 drafts have placeholder problems (codes_differ 134, missing 105, inflected 90). Mean agreement (chrF) 0.47; 624 rows agree exactly. Lowest agreement is short labels: weekday abbreviations (Tue → T/Di/W) and one-word names (Goby → Goby/Aluspinnad/Härg) — these need the glossary and a context-aware engine, not more MT. Formal register in drafts: eng 70, ger 11, rus 162 — German-based drafts are the most informal. Glossary table: 2,010 terms (items, furniture, hats, boots, buildings, skills, seasons), each with drafts. 96 tests |
| Self-hosted TartuNLP | **Done; engine 1 runs on Prometheus.** `~/sdvet/tartunlp` (docker compose: RabbitMQ + translation-api + worker built from source, torch 1.13.1/CUDA 11.7), API `http://localhost:8000/v2` in WSL. Output identical to the public API on all test lines. ~6.5 sentences/s (≈2 h for all rows × 3 sources), 1.5 GB VRAM, 9 GB RAM, 11.6 GB disk. GPU workaround: mount `/usr/lib/wsl` + `LD_LIBRARY_PATH` because the NVIDIA container toolkit 1.13.5 is too old for driver 591.86 (proper fix needs sudo). Model weights state no licence |
| Local LLMs | **Fit confirmed, one at a time** (≈2.2 GB VRAM is taken at idle by the desktop + TartuNLP). llama.cpp b12816 Windows CUDA 12.4 in `C:\Users\dyydt\Dev\sdvet\llama`, models in `…\sdvet\models` (24 GB). TranslateGemma 12B Q5_K_M: 9.0 GB, 34 tok/s; informal register; keeps most tags but dropped a trailing one and glued a case ending to one (`check()` catches both); "Parsnip" → "porru" (leek), so glossary terms must be enforced afterwards; use raw `/completion`, not the chat endpoint. EstLLM-8B-Instruct Q6_K: 6.5 GB; naive 1–5 naturalness prompt barely separates good from bad lines (4.29 / 4.24 / 4.12) — needs a better prompt with examples before it is useful. EstLLM-8B base Q8_0: 8.4 GB; llama-server cannot return prompt-token log-probs (one request per token works but is too slow for 175k words) — score with a single forward pass in Python instead, and replace placeholders with neutral words first because they dominate the score. WSL cannot reach a server on Windows (firewall; adding a rule needs admin), so **decided (28 Nov): run llama.cpp inside WSL** next to TartuNLP. **Done:** `~/sdvet/llama` (image `llama-cpp-cuda:b12816` built from source, 2.2 GB; `./llama.sh start <model.gguf>` / `stop`), `http://localhost:8080`. Load models from ext4 `~/sdvet/models` (14 s) not `/mnt/c` (~100 s). With TartuNLP up, TranslateGemma brings VRAM to 11.3/12.3 GB, so one LLM at a time |
| Phase 1: TranslateGemma pass (ui + items) | **Done** (28 Nov, ~2.6 h): en 7,310, de 7,305, ru 7,308 drafts (~2.3 rows/s, ~36 tok/s). Worse than TartuNLP on placeholders: 1,310 missing and 1,540 codes_differ (it rewrites `{0}` as `[Nimi]`) vs 18 / 134 for TartuNLP; 70 runaways. Translates names TartuNLP leaves in English, but sometimes invents (Dwarf Scroll II → "long-haired cats, second series"). More formal "you" than TartuNLP (teie: en 150, de 66, ru 111). Matches the same-source TartuNLP draft exactly in ~14% of rows. Row agreement across all 6 drafts: median 0.44. **Conclusion:** useful as a vote and for names, not as the primary draft; placeholder-broken TranslateGemma drafts should be dropped rather than queued. 115 tests |
| Engine 2 (Claude) | Switched from Grok 4.7 via Cursor on 5 Dec. Tooling: `python -m sdvet.passes.claude_batches make|import|status` (batches of 40 rows with en/de/ru/fr, codes map, clean drafts, glossary; 133 tests). **Pilot** (80 random ui/items rows, same batches): Opus 5.5 and Sonnet 5.5 both 0 placeholder problems and 0 formal-register hits (machine drafts: TranslateGemma 4–8 problems and 3–4 formal per source, TartuNLP 0–1 and 1–2). Opus vs Sonnet identical on 38/80, chrF 0.80; both ~0.55–0.58 against TartuNLP-eng. Differences are mostly item-name choices; Sonnet made one case-government error (a partitive object after *kostma*) and left "Gotoro Empire'ist" half-English; Opus was more idiomatic (it picked set phrases where Sonnet translated word for word). ~1–1.5 min per 2 batches for either. **Chosen: Opus 5.5.** Bulk run of 183 ui+items batches started 5 Dec in four parallel Claude tasks. Rule clarified for translators: character/place/festival names stay English; item, furniture, clothing, crop, fish, tool and building names are translated |
| Phase 1: Claude pass (ui + items) | **Done** (5–6 Dec). Opus 5.5 in four parallel tasks, 183 batches, 7,309 rows: 7,294 clean, 15 deliberately identical to English (names, calzone/taco/burrito, am/pm, dwarvish cipher, `{0}g`, credits images); 0 placeholder problems. Translators coined proper words where glossary candidates were wrong (Slingshot → kada, not "Libastumine"; Hoe → kõblas; Forage → korilus, not "Söötmine"). Checker fixes: `@` before a letter is literal (`@ConcernedApe`); `{0}g` gold unit is not an inflection. 135 tests |
| Terminology consistency | **Done** (6 Dec). 1,970 terms checked; 68 inconsistent before, 36 after (all homonyms, idioms or inflections the stem check can't follow); 128 rows changed. Decisions in `~/sdvet/work/glossary_decisions.json` (104), report `term_report.tsv`; the owner can override any. Open: English NPC names with Estonian case endings ("Wizardi torn"); Professor Snail kept English; non-text rows in `Strings/credits` (sprite commands, name lists) to drop from extraction; `[letterbg …]` should be structural |
| First playable pack (ui + items) | **Built and installed** (6 Dec): `python -m sdvet.build --groups ui,items --out …` → `Mods\[CP] Eesti keel (dev)` (UniqueID `sdvet.EestiKeel`, 0.1.0-dev). 6,941 entries in 31 assets from 7,112 Claude rows (field-level rebuild of `/` records keeps other fields byte-identical; one `Include` file per asset). Skipped: 169 identical to English, 35 `Strings/credits` (list asset, not patched yet), 28 non-text credits lines, 1 without candidate. SMAPI loads it with no errors or warnings. **Not yet seen in Estonian in-game**: the owner picks the Estonian button on the title screen. 144 tests |
| Owner's first in-game test (6 Dec) | Fixed: language button was the vanilla Magyar image → new "EESTI" button (174×78, normal + hover) cut from vanilla letters; title buttons are images (`Minigames/TitleButtons`) → Estonian variant for `et` (UUS, LAADI, KOOS — "Ühismäng" doesn't fit and lacks glyphs —, VÄLJU, TAGASI, "Arendanud" splash), intro sign 0,8 km, SKIP → ">>>"; Meadowlands/Waterfall farm names → Niidufarm/Kosefarm; Random Seed → Juhuseeme and the other advanced options rewritten (stored as reviewed `final_text`, reviewer `owner-feedback`). Steam launch options now start SMAPI. Images regenerated by `tools/make_textures.py`. Later: other localized textures (`Cursors` parts, `Billboard`, `JunimoNote`, `JojaCDForm`, map signs). 153 tests |
| New-game crash (6 Dec) | **Fixed.** `ModLanguage` has no defaults for `TimeFormat`/`ClockTimeFormat`/`ClockDateFormat`, so `DayTimeMoneyBox.draw` threw on the first in-game frame. Now set: `[HOURS_24_00]:[MINUTES]` (both), `[DAY_OF_WEEK] [DAY_OF_MONTH].`, `NumberComma` " ", `UseGenderedCharacterTranslations` false. Verified in-game on the owner's save: "E 1." / "07:50", money "1 234 567". Any custom language must set these fields. 154 tests |
| Full import, all groups (6 Dec) | **Done.** Claude batches imported for maps 747, mail 313, dialogue 3,814, events 2,921 and other 329 rows. 15,527 rows shipped, of which 35 are `Strings/credits` lines that can't be patched yet (list asset). Grok 4.7 second-opinion review: 48 suggestions, 18 applied automatically, 24 open. Event-script quote fix (a straight `"` inside a quoted segment becomes `'`) and a build round-trip test on the real content |
| GitHub repo (6 Dec) | Connected: [dyyd/stardew-valley-estonian](https://github.com/dyyd/stardew-valley-estonian) (private). The README progress table is generated by `tools/progress.py` |
| Owner decisions #5 and bundle frame (6 Dec) | Tiger Slime = Tiigerlimukas (Tiigerlimuka muna, Tiigerlimukate salu); Yam = Jamss, declined like *kass* (Glasuuritud jamss, Jamsiseemned; no "bataat" left). 5 rows, `tools/apply_owner_notes_5.py`, reviewer `owner-feedback`. Bundle frame `JunimoNote_BundleName` "Pakk: {0}" → "{0} pakk": the remix names were already genitives ("Laste", "Aia"), so the 21 standard names that were nominatives became genitives too ("Kevadsaagi pakk", "Jõekalade pakk"), reviewer `import-todo`. Rebuilt and reinstalled; font audit clean. 199 tests |
| Fonts with š/ž | **Done** ([#1](https://github.com/dyyd/stardew-valley-estonian/issues/1), PRs #21/#22): with Font Smasher the pack ships š ž „ “ ” … – from a glyph bundle; without it the build ships the sh/zh / ASCII fallback. Since [#23](https://github.com/dyyd/stardew-valley-estonian/issues/23) the DB holds the real spelling and punctuation (`tools/apply_real_spelling.py`); words that were rephrased to avoid š/ž wait for the owner's decision |
| Placeholder format | Decided: `<x id="N"/>` tags survive TartuNLP and are reordered correctly |

## Where things run now (Dec 2026)

The Phase 0 table above describes the first setup, everything on Prometheus. Since then:

- **Master database** on the t3code VM at `~/sdvet/work/strings.db`, backed up nightly by `~/sdvet/snapshot.sh`.
  The proofreading tool (`python -m sdvet.review.server`) runs there as a systemd user unit on port 8770
  (`--host 0.0.0.0`, reachable from the home network).
- **GPU workers** (Prometheus and the PlayStation) never write to the master. Each takes a snapshot copy, runs its
  passes (TartuNLP, TranslateGemma, quality scorers) into it and sends the worker DB back; it is merged with
  `tools/merge_worker_db.py` (snapshot first, `--dry-run` first).
- **Unpacked game content** lives on each machine that needs it. Code finds it without flags (`src/sdvet/paths.py`):
  `--content`, else `$SDVET_CONTENT`, else the first existing of `~/sdvet/content-unpacked`,
  `/mnt/c/Users/dyydt/Dev/sdvet/content-unpacked`, `F:\sdvet\content-unpacked` (Windows) and the repo's `content/`.

## Phases and open questions

Phase 0 is the cheap check that decides the rest: if š and ž are missing from the fonts, a bitmap font joins the critical path. Each gate has to pass before the next phase starts. Durations are left out until phase 0 gives the word count.

| Phase | Work | Gate to move on |
| --- | --- | --- |
| 0 · Prove it | Stub `et` language with õ ä ö ü š ž; unpack Content; count strings and words per group; stand up self-hosted TartuNLP and compare 200 lines against the public API; confirm TranslateGemma and EstLLM fit in 12 GB; one engine-2 batch through T3 Code end to end | All six letters render or a font plan exists; word counts known; engine 1 location chosen |
| 1 · Glossary and one group | Glossary reviewed by hand; full pipeline on UI and item names; 200–300 random rows rated | Score weights fitted; multi-source prompt A/B decided |
| 2 · Full machine draft | All groups through engines 1–3, scored and queued; first playable pack built | Every row passes the hard checks |
| 3 · Proofread worst first | Queue by priority; in-game playthrough per group; re-fit weights every 500 reviewed rows | Every row above the cutoff reviewed; one in-game year played in Estonian |
| 4 · Release and updates | Public GitHub release with issue template; after it is tested in play, consider Nexus; on a game update, re-extract and re-queue only the rows whose English changed | — |

**Open work** is tracked as [GitHub issues](https://github.com/dyyd/stardew-valley-estonian/issues): one issue per task, closed by the commit that finishes it.

Decided:
- [x] Self-hosted TartuNLP vs the public API: output identical on all test lines.
- [x] Claude model for the batches: Opus 5.5 (pilot, 5 Dec).
- [x] š/ž: the vanilla fonts lack them; Font Smasher plus the pack's glyph bundle add them (#1), the build makes an sh/zh fallback, and texts use the real spelling again (#23).
- [x] Licence: MIT for code, translation all rights reserved (#9).
- [x] Asking TartuNLP about the model licence: dropped by the owner (#10).

## Sources

- [Stardew Valley Wiki: Modding:Custom languages](https://stardewvalleywiki.com/Modding:Custom_languages) (blocked automated reading; facts from search results)
- [Steam store page: supported languages](https://store.steampowered.com/app/413150/Stardew_Valley/)
- [TartuNLP translation API config](https://api.tartunlp.ai/translation/v2): `ger-est` and `rus-est` are offered, French is not
- [TartuNLP translation-worker](https://github.com/TartuNLP/translation-worker) and its [example config](https://github.com/TartuNLP/translation-worker/blob/main/config/config.yaml); [translation-api](https://github.com/TartuNLP/translation-api); [synest-fully-modular](https://huggingface.co/tartuNLP/synest-fully-modular)
- [google/translategemma-12b-it](https://huggingface.co/google/translategemma-12b-it): one source language per prompt
- [Unbabel wmt22-cometkiwi-da](https://huggingface.co/Unbabel/wmt22-cometkiwi-da) and the [COMET README](https://github.com/Unbabel/COMET): Estonian is in the covered-language list
- [Llama-3.1-EstLLM-8B-Instruct-1125](https://huggingface.co/tartuNLP/Llama-3.1-EstLLM-8B-Instruct-1125), [EstLLM paper](https://arxiv.org/abs/2603.02041)
- [G-Eval (Liu et al., 2023)](https://arxiv.org/abs/2303.16634)
- [Shahnazaryan, Simianer and Wuebker, Contextual Cues in Machine Translation (2025)](https://arxiv.org/abs/2503.07195)
