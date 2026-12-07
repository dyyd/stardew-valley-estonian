# PENI easter egg on the dog note (proposal, not enabled)

The DOG note by the trash cans in Pelican Town (`Maps/<season>_town`, the paper at x 241-254, y 45-51) reads
**KOER** in the pack. **PENI** (colloquial for a dog, a little cheeky) is built from the same letters
(`tools/image_e2_town.py`, `dog_recipe`) and shown on the E2 review page. It is an easter egg: it should show
rarely, not replace KOER.

Nothing here is wired into the build. The shipped pack stays byte-identical until the owner approves.

## Proposed patch

A second `EditImage` with the PENI note, after the KOER patch, on the same area of each season sheet, gated
on the language and one extra condition:

```json
{
  "Action": "EditImage",
  "Target": "Maps/spring_town",
  "FromFile": "assets/easter/spring_town_dog_peni.png",
  "ToArea": { "X": 241, "Y": 45, "Width": 14, "Height": 7 },
  "PatchMode": "Replace",
  "When": { "Language": "et", "Weather": "Rain" }
}
```

(The same patch goes in for `summer_town`, `fall_town` and `winter_town`, with each season's PNG. Winter has
no rain, so with this condition the egg never shows in winter, which is acceptable.)

## Choice of condition

1. **Recommended: `"Weather": "Rain"`.** The joke is a wet dog, a "peni". It is easy to see (it changes in the
   morning with the weather), and it needs no config or randomness. Content Patcher re-checks `Weather` at the
   start of each day.
2. **A 1-in-20 day:** `"Query: {{Random: {{Range: 1, 20}}}} = 1": true`. This is rarer and more of a surprise,
   but hard to check or find.
3. **A config switch:** a `ConfigSchema` field `PeniEasterEgg` (`true`/`false`, default `false`) and
   `"PeniEasterEgg": true` in `When`. Players choose it in Generic Mod Config Menu. This is the safest, but it
   is no longer a surprise.

The options can be combined, e.g. the config switch on and rain.
