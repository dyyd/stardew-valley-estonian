# Stardew Valley eesti keeles

[English](README.md) · **Eesti keeles**

Eestikeelne tõlge mängule **Stardew Valley 1.6**, arvutis (Steam). Tõlge on
[Content Patcheri](https://www.nexusmods.com/stardewvalley/mods/1915) sisupakk, mis töötab
[SMAPI](https://smapi.io/) abil. Suurem osa tekstist on tõlgitud masina abiga ja seda loetakse
mängus üle, kõige halvemad read kõigepealt. Konarlikke kohti tuleb ette, nii et palun anna neist teada.

> Seis: pooleli, veel välja antud ei ole. Menüüd, esemed, ülesanded, dialoogid, vahestseenid, kirjad
> ja sildid on tõlgitud. Osa piltidesse joonistatud tekstist on veel inglise keeles (vaata
> [Puudused](#puudused)).

Arendusinfo (kuidas tõlge valmib, millised mudelid tõlkisid, väljalasete tegemine) on
[ingliskeelses README-s](README.md#how-this-repo-is-developed).

## Edenemine

<!-- progress:start -->
| Samm | **Tekst** (15 809 rida) | **Pildid tekstiga** (15) |
|---|---|---|
| 1. Masintõlke mustandid: TartuNLP + TranslateGemma (en/de/ru) | `█████░░░░░` 46% | – |
| 2. Tõlgitud: Claude Opus 5.5 (see tekst on pakis) | `██████████` 98% | `███░░░░░░░` 27% |
| 3. Teine arvamus: Grok 4.7 | `██░░░░░░░░` 18% | – |
| 4. Tähenduse kontroll: CometKiwi + tagasitõlge (TartuNLP et→en) | `██████████` 98% | – |
| 5. Loomulikkuse hinne: EstLLM-8B | `██████████` 98% | – |
| 6. Kohustuslikud kontrollid: koodid, külge kleepunud käändelõpud, fondi tähed | `██████████` 98% | – |
| 7. Inimene on üle lugenud | `░░░░░░░░░░` 2% | `░░░░░░░░░░` 0% |

<sub>Uuendatud 2026-12-06 skriptiga `tools/progress.py`. Rida loetakse tõlgituks, kui pakk näitab seda eesti keeles; üle loetud tähendab, et inimene luges rea läbi ja kiitis heaks (mängus või ülevaatustööriistas). Piltide nimekiri on failis [notes/images.json](notes/images.json).</sub>
<!-- progress:end -->

## Paigaldamine

### Mida on vaja

- Stardew Valley **1.6.15** või uuem (arvuti, Steam). Androidi ja mängukonsoolide versioonid selliseid
  mode laadida ei saa.
- **SMAPI 4.x**: <https://smapi.io/>
- **Content Patcher 2.9 või uuem**: <https://www.nexusmods.com/stardewvalley/mods/1915>

Stardew pakub ainult oma 12 sisseehitatud keelt, nii et iga lisakeel vajab modide laadijat.
Muutmata mängus eesti keeles mängida ei saa.

### Sammud

1. Paigalda SMAPI selle paigaldusprogrammiga. Seejärel pane Steam mängu SMAPI kaudu käivitama:
   Steami **Library** → paremklõps mängul **Stardew Valley** → **Properties** → **General** →
   **Launch Options** ja kleebi sinna (muuda teed, kui sinu mängud on mujal):
   ```
   "C:\Program Files (x86)\Steam\steamapps\common\Stardew Valley\StardewModdingAPI.exe" %command%
   ```
   Linuxis ja macOS-is selgitab SMAPI paigaldusprogramm, mida teha.
2. Paki **Content Patcher** lahti mängu kausta `Mods`.
3. Laadi selle repo [Releases-lehelt](https://github.com/dyyd/stardew-valley-estonian/releases)
   alla `EestiKeel-<versioon>.zip` (eelversioonid on nii märgitud) ja paki see lahti kausta `Mods`,
   nii et tekib kaust `Mods/[CP] Eesti keel/`, milles on `manifest.json`, `content.json` ja
   `LICENSE.md`. Zip-faili kõrval oleva `.sha256` failiga saab kontrollida, et allalaadimine õnnestus.
4. Vajuta Steamis **Play**. Mängu kõrvale avaneb must SMAPI aken. Laaditud modide nimekirjas
   peaksid olema `Eesti keel` ja `Content Patcher`.
5. Ava avaekraanil keelemenüü (gloobusega nupp) ja vali **EESTI**.

Mäng jätab valitud keele meelde, nii et järgmistel kordadel käivitub see kohe eesti keeles.
Käivitusvalikut (Launch Options) on siiski vaja: see paneb Steami mängu SMAPI kaudu käivitama. Ilma
SMAPI-ta ei laadita ühtegi modi, siis kaob EESTI menüüst ja mäng läheb tagasi mõnele
sisseehitatud keelele. (Võid ka `StardewModdingAPI.exe` otse käivitada. Käivitusvalik lihtsalt
laseb edasi kasutada Steami Play-nuppu.)

Eemaldamiseks kustuta kaust `Mods/[CP] Eesti keel/`. Mod sinu salvestusi ei muuda. Ilma modita
mängimiseks piisab, kui vahetad keele tagasi inglise keeleks.

Juhised tehisintellekti agendile, kes modi sinu eest paigaldab, on
[ingliskeelses README-s](README.md#instructions-for-an-ai-agent-installing-this-mod).

## Puudused

### Veel tõlkimata

- **Piltidesse joonistatud tekst**: kogukonna teadetetahvli pealkiri ("Help Wanted"), kalendri
  nädalapäevade pealkirjad, esimese päeva õpetusvihjed, mis libisevad sisse vasakult, päeviku silt
  "NEW!", aastaaegade nimed ja mõned teised `LooseSprites/Cursors` pildi tükid, junimode pakkide
  märkmed, Joja ankeet ja kaardile maalitud sildid (Pierre'i "High quality seeds", kanalisatsiooni
  luugi silt, aia "dog"-silt). Avaekraani nupud, keelenupp, sissejuhatuse teeviit ja vahestseeni
  vahelejätmise nupp on juba eesti keeles.
- **Lõputiitrid** (nimekirja tüüpi fail, mida pakk veel muuta ei oska) ja kõrbefestivali
  (Desert Festival) sündmuste fail.
- **Nimed jäävad meelega inglise keelde**: tegelased (Linus, Pierre), kohad (Pelican Town, Calico
  Desert) ja poed. Ametinimed on tõlgitud: Wizard → **Võlur**, Dwarf → **Kääbus**. Pidude nimed on
  tõlgitud (Munapüha, Lilletants, Talvetähe pidu jne).

### Meelega "vale" eesti keel

- **Ei š-i ega ž-i.** Mängu fondid ei oska neid tähti joonistada (nende asemel on kastike), seega:
  - sõnad, millele ei leidu eestikeelset asendust, kirjutatakse **sh** ja **zh** abil: *Artishokk*
    (artišokk), *Baklazhaan* (baklažaan), *Anshoovis* (anšoovis);
  - teised sõnad on ümber sõnastatud: tšilli → *Terav pipar*, šokolaad → *kakao-*, šortsid →
    *Lühkarid*, džungel → *Vihmamets*, režiim → *viis/kasutus*, Marnie rantšo → *Marnie karjatalu*;
    inglise *cutlass* on *Piraadimõõk*.
- **Ainult lihtsad kirjavahemärgid.** Fontides pole eesti „jutumärke“, mõttekriipsu ega
  kolmikpunkti märki, seega kasutab pakk märke `"`, `-` ja `...` (poe lahtiolekuaeg on
  `12:00-24:00`).
- **Mängu lisatud nimesid ei saa käänata.** Mäng paneb lausetesse nimesid ja esemeid (sinu nimi,
  sinu talu, juhuslik ese) ning eesti keeles tuleks neile tavaliselt lisada käändelõpp. Need laused
  on ümber sõnastatud nii, et lisatud sõna jääb algvormi ("Mesi (X)", "sina ja X", "X talus"), mis
  võib kõlada veidi kangelt. Inglise "a/an" kohale ei lisata midagi.
- **Avaekraani nupud** on kokku pandud tähtedest, mis on välja lõigatud ametlike tõlgete piltidelt.
  "Co-op" on **KOOS**, sest "Ühismäng" ei mahu ära ja piltidel pole tähti H, M ega G. Vaheekraanil
  "Developed by" on sõnas **Arendanud** *u* asemel tagurpidi *n*.
- **Vormingud**: 24-tunnine kell (`06:00`), kuupäevad kujul `E 1.` (nädalapäeva täht ja päev),
  tuhandeid eraldab tühik (`1 234 567`).
- **Pöördumine**: külaelanikud räägivad sinuga sina-vormis. Mõnes reas on meelega viisakas või
  mitmuse *teie* (ärikiri, pöördumine paari või rahvahulga poole).

## Probleemidest teatamine

Ava GitHubis uus [issue](https://github.com/dyyd/stardew-valley-estonian/issues) ja kirjelda, mida
nägid ja kus (milline menüü, tegelane, koht või sündmus). Lisa tekst nii, nagu see mängus paistis,
olgu eesti või veel inglise keeles, ja kui sul on ettepanek, siis ka see, mida ootaksid selle
asemel. Kõige rohkem aitavad ekraanipildid, eriti tõlkimata teksti või piltide puhul. Kirjutada
võid eesti või inglise keeles.

## Litsents

- **Kood** (tööriistad, testid, ehitusskriptid, dokumentatsioon): [MIT](LICENSE).
- **Tõlge** (paki eestikeelne tekst ja pildid ning siinsed tõlkeandmed): kõik õigused kaitstud.
  Pakki võid kasutada mängimiseks ning jagada linke ja ekraanipilte, kuid uuesti üles laadimiseks,
  muudetud versioonideks ja teistes modides kasutamiseks on vaja luba. Vaata
  [LICENSE-TRANSLATION.md](LICENSE-TRANSLATION.md) (inglise keeles). Luba saad küsida issue kaudu.
- Stardew Valley ja selle sisu © ConcernedApe. Projekt ei sisalda mängu faile ega anna mingeid
  õigusi mängu sisule. See on mitteametlik fännitõlge.
