# Estonian style guide (draft)

- NPCs address the player informally: **sina** (sa, sul, sind), never the formal "teie/te/soovite".
- Place names, business names, festivals and titles are translated (see the glossary) and
  inflected normally: Pelikanilinn, Tähepiisa kõrts, Munapüha, Võlur.
- Personal names and the brands Joja and Qi stay English and are inflected normally. Keep the
  apostrophe before an Estonian ending (Pierre'i, not Pierre i or Pierrei).
- "Stardew Valley" stays English.
- junimo is lowercase as a species (junimo, junimod). Junimo Kart stays the game's name.
- Placeholders `<x id="N"/>` must each appear exactly once. Never attach a case ending or hyphen-suffix to one
  (`<x id="1"/>-ga`, `<x id="1"/>ile` are wrong): the game pastes a word there at runtime. Rephrase so the slot
  stays in the nominative, or put a noun next to it ("sõber <x id="1"/>", "talunik <x id="1"/>").
- Keep the tone of the original: short, friendly, small-town. Prefer natural spoken Estonian over word-for-word.
- Use the glossary term when one is given.

## Spelling and punctuation

- Write real Estonian spelling: **š ž Š Ž are allowed and preferred** (artišokk, baklažaan, anšoovis, šokolaad,
  žürii). Never write the sh/zh workaround yourself and never rephrase to avoid š/ž.
- Use Estonian punctuation in running text: quotes „nii“ (opening „ low, closing “ high), the en dash with spaces
  for a dash ("Pood – avatud"), and the ellipsis character … . Keep hyphens inside words (võib-olla) and plain
  numbers as they are.
- The pack ships two text modes: with Font Smasher the real spelling, without it a fallback the vanilla fonts can
  draw (š→sh, ž→zh, „“→", …→..., –→-). The build makes the fallback automatically; write only the real spelling.
- Length limits (`max_len`, UI labels and buttons) are counted on the **fallback** spelling, which is longer
  (each š/ž is two letters, … is three dots): a label must still fit when every š/ž becomes sh/zh.
- Don't put Estonian quotes or dashes inside or right next to game codes, and never use „“ where a double quote is
  part of the game's syntax (event scripts quote with ', keep that).
