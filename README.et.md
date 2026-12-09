# Stardew Valley eesti keeles

[English](README.md) · **Eesti keeles**

Eestikeelne tõlge mängule **Stardew Valley 1.6**, arvutis (Steam). Tõlge on
[Content Patcheri](https://www.nexusmods.com/stardewvalley/mods/1915) sisupakk, mis töötab
[SMAPI](https://smapi.io/) abil. Suurem osa tekstist on tõlgitud masina abiga ja see toimetatakse
inimese poolt üle, kõige halvemad read kõigepealt. Konarlikke kohti tuleb ette, nii et palun anna
neist teada.

> Seis: pooleli, veel välja antud ei ole. Menüüd, esemed, ülesanded, dialoogid, vahestseenid, kirjad
> ja sildid on tõlgitud. Osa piltidesse joonistatud tekstist on veel inglise keeles (vaata
> [Puudused](#puudused)).

Arendusinfo (kuidas tõlge valmib, millised mudelid tõlkisid, väljalasete tegemine) on
[ingliskeelses README-s](README.md#how-this-repo-is-developed).

## Edenemine

<!-- progress:start -->
| Kiht | **Tekst** (15 860 rida) | **Pildid tekstiga** (123 tõlkida) |
|---|---|---|
| **Tõlge** | | |
| Tõlgitud: Claude Opus 5.5 (see tekst on pakis) | `██████████` 98% | `██████████` 98% |
| Masintõlke mustandid (abiks tõlkijale): TartuNLP + TranslateGemma (en/de/ru) | `██████████` 97% | – |
| **Automaatsed kontrollid** | | |
| Kohustuslikud kontrollid: koodid, külge kleepunud käändelõpud, fondi tähed | `██████████` 98% | – |
| Teine arvamus: Grok 4.7 (üle vaadatud read) | `██████████` 100% (2% puhul pakkus muudatust) | – |
| Tähenduse kontroll: CometKiwi + tagasitõlge (TartuNLP et→en) | `██████████` 98% | – |
| Loomulikkuse hinne: EstLLM-8B | `██████████` 98% | – |
| **Inimesed** | | |
| Inimene on üle lugenud | `█░░░░░░░░░` 6% | `██████████` 98% |

Iga rida loetakse eraldi: kihid on üksteisest sõltumatud ja tõlge tehakse mängu inglis-, saksa-, vene- ja prantsuskeelse teksti põhjal, masintõlke mustandid on vaid abiks.

<sub>Uuendatud 2026-12-09 skriptiga `tools/progress.py`. Rida loetakse tõlgituks, kui pakk näitab seda eesti keeles; üle loetud tähendab, et inimene luges rea läbi ja kiitis heaks (mängus või ülevaatustööriistas). Pilt loetakse tõlgituks, kui pakk näitab eestikeelset versiooni, mille omanik piltide vahekaardil valis; 24 pilti jäävad teadlikult ingliskeelseks (kaubamärgid, logod). Piltide nimekiri on failis [data/translations/images.json](data/translations/images.json).</sub>
<!-- progress:end -->

## Paigaldamine

### Mida on vaja

- Stardew Valley **1.6.15** või uuem (arvuti, Steam). Androidi ja mängukonsoolide versioonid selliseid
  mode laadida ei saa.
- **SMAPI 4.x**: <https://smapi.io/>
- **Content Patcher 2.9 või uuem**: <https://www.nexusmods.com/stardewvalley/mods/1915>
- Soovitatav: **Font Smasher** (autor ichortower): <https://www.nexusmods.com/stardewvalley/mods/38900>
  (lähtekood: <https://github.com/ichortower/FontSmasher>). Selle abil lisab pakk mängu fontidesse
  tähed š ja ž ning eesti kirjavahemärgid („“ – …). Ilma selleta töötab pakk ikka, aga kirjutab
  **sh/zh** ja kasutab lihtsaid märke `"`, `-` ja `...`.

Stardew toetab ainult 12 sisseehitatud keelt, seetõttu vajab iga lisakeel modide laadijat.
Muutmata mängus eesti keeles mängida ei saa.

### Sammud

1. Paigalda SMAPI selle paigaldusprogrammiga. Seejärel pane Steam mäng SMAPI kaudu käima:
   Steami **Library** → paremklõps mängul **Stardew Valley** → **Properties** → **General** →
   **Launch Options** ja kleebi sinna (muuda asukohta, kui sinu mäng on mujal):
   ```
   "C:\Program Files (x86)\Steam\steamapps\common\Stardew Valley\StardewModdingAPI.exe" %command%
   ```
   Linuxis ja macOS-is selgitab SMAPI paigaldusprogramm, mida teha.
2. Paki **Content Patcher** lahti mängu kausta `Mods`, samuti **Font Smasher**, kui soovid
   tähti š ja ž (soovitatav).
3. Laadi selle repo [Releases-lehelt](https://github.com/dyyd/stardew-valley-estonian/releases)
   alla `EestiKeel-<versioon>.zip` (eelversioonid on nii märgitud) ja paki see lahti kausta `Mods`,
   nii et tekib kaust `Mods/[CP] Eesti keel/`, milles on `manifest.json`, `content.json` ja
   `LICENSE.md`. Zip-faili kõrval oleva `.sha256` failiga saab kontrollida, et allalaadimine õnnestus.
4. Vajuta Steamis **Play**. Mängu kõrvale avaneb must SMAPI aken. Laaditud modide nimekirjas
   peaksid olema `Eesti keel` ja `Content Patcher` (ning `Font Smasher`, kui see on paigaldatud).
5. Ava avaekraanil keelemenüü (gloobusega nupp) ja vali **EESTI**.

Mäng jätab valitud keele meelde, nii et järgmistel kordadel käivitub see kohe eesti keeles.
Käivitusvalikut (Launch Options) on siiski vaja: see paneb Steami mängu SMAPI kaudu käivitama. Ilma
SMAPI-ta ei laeta ühtegi modi, siis kaob EESTI menüüst ja mäng läheb tagasi mõnele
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
  luugi silt, aia "dog"-silt).
- **Isikunimed jäävad inglise keelde**: tegelased (Linus, Pierre) ning kaubamärgid Joja ja Qi.
  Need käänduvad tavaliselt (Pierre'i). Kohad, ärid, peod ja ametinimed on tõlgitud
  (Pelikanilinn, Tähepiisa kõrts, Munapüha, Võlur). "Stardew Valley" jääb inglise keelde. Vaata
  [Nimed](#nimed).

### Meelega "vale" eesti keel

- **š, ž ja eesti kirjavahemärgid vajavad Font Smasherit.** Mängu enda fondid ei oska joonistada
  tähti š, ž, Š, Ž, eesti „jutumärke“, mõttekriipsu ega kolmikpunkti märki (nende asemel on
  kastike). Kui [Font Smasher](https://www.nexusmods.com/stardewvalley/mods/38900) on paigaldatud,
  lisab pakk need märgid fontidesse. Ilma selleta läheb pakk ise üle:
  - **sh/zh** kirjapildile: *Artishokk* (artišokk), *Baklazhaan* (baklažaan), *Anshoovis* (anšoovis);
  - lihtsatele kirjavahemärkidele `"`, `-` ja `...` (poe lahtiolekuaeg on `12:00-24:00`).

  Tõlgitud read kasutavad seda õiget kirjapilti ja eesti kirjavahemärke. Ilma Font Smasherita
  läheb pakk ise üle sh/zh kirjapildile ja lihtsatele märkidele.
  Mõni sõna on meelega teisiti: *cutlass* on *Piraadimõõk* ja ühes reas on *kitšilik* asemel
  *üle võlli*. Marnie rantšo on tõlkes *Marnie karjatalu*.
  Lisatud tähed on joonistatud mängu enda tähtede stiilis, nii et teiste fondimodidega (näiteks
  Cobalt Sans) ei sobi need kokku, ja modid, mis muudavad paksu fondi värvi, jätavad need
  tavaliseks pruuniks. Font Smasheri autori sõnul ei tööta see koos modiga Font Settings.
- **Mängu lisatud nimesid ei saa käänata.** Mäng paneb lausetesse nimesid ja esemeid (sinu nimi,
  sinu talu, juhuslik ese) ning eesti keeles tuleks neile tavaliselt lisada käändelõpp. Need laused
  on ümber sõnastatud nii, et lisatud sõna jääb algvormi ("Mesi (X)", "sina ja X", "X talus";
  menüüdes ja vestluses *Talu "X"*), mis võib kõlada veidi kangelt. Farm on alati *talu* ja farmer
  *talunik*. Inglise "a/an" kohale ei lisata midagi.
- **Avaekraani nupud** on kokku pandud tähtedest, mis on välja lõigatud ametlike tõlgete piltidelt.
  "Co-op" on **KOOS**, sest "Ühismäng" ei mahu ära ja piltidel pole tähti H, M ega G. Vaheekraanil
  "Developed by" on sõnas **Arendanud** *u* asemel tagurpidi *n*.
- **Vormingud**: 24-tunnine kell (`06:00`), kuupäevad kujul `E 1.` (nädalapäeva täht ja päev),
  tuhandeid eraldab tühik (`1 234 567`).
- **Pöördumine**: külaelanikud räägivad sinuga sina-vormis. Mõnes reas on meelega viisakas või
  mitmuse *teie* (ärikiri, pöördumine paari või rahvahulga poole).

## Nimed

Isikunimed jäävad inglise keelde ja käänduvad hariliku eestikeelse lõpuga. Lõpu ees on
apostroof (Pierre'i, mitte Pierre i). Kaubamärgid Joja ja Qi jäävad samuti inglise keelde ja
käänduvad samamoodi. "Stardew Valley" ei muutu. **junimo** on liigisõna ja kirjutatakse
väiketähega (junimo, junimod); Junimo Kart jääb mängu nimeks. Kohad, ärid, peod ja ametinimed
on tõlgitud. Tabelis on nimetav kääne, et ingliskeelsest vikist oleks lihtne järge otsida.

### Kohad

| Eesti | Inglise |
|---|---|
| Pelikanilinn | Pelican Town |
| Pelikanirand | Pelican Beach |
| Zuzulinn | Zuzu City |
| Kirjukõrb | Calico Desert |
| Kirjukuju | Calico Statue |
| Kirjupitsa | Calico Pizza |
| Kirjukosk | Calico Falls |
| Koljukoobas | Skull Cavern |
| Ingverisaar | Ginger Island |
| Tuhamahla mets | Cindersap Forest |
| Salamets | Secret Woods |
| Sõnajalasaared | Fern Islands |
| Sõnajalamaa Vabariik | Ferngill Republic |
| Kalliskivimeri | Gem Sea |
| Gotoro keisririik | Gotoro Empire |
| Gramplila | Grampleton |
| Preeriasaar | Prairie Island |
| Sinisoo künkad | Bluemire Hills |
| Paju tänav | Willow Lane |
| Jõe tee | River Road |
| Mäe tee | Mountain Road |
| Lossiküla | Castle Village |
| Korvilinn | Basket Town |
| Männimäe | Pine Mesa City |
| Pardineem | Point Drake |
| Ministriorg | Minister Valley |
| Josa kindlus | Fort Josa |
| Kesteriorg | Chestervale |
| Tankerisalu | Tanker Grove |
| Gungeri tn | Gunger St. |
| Nõiaonn | Witch's Hut |

### Ärid

| Eesti | Inglise |
|---|---|
| Tähepiisa kõrts | Stardrop Saloon |
| Sandy oaas | Sandy's Oasis |
| Spaa | Spa |
| Spaa | Bathhouse |
| Qi klubi | Qi's Casino |
| Seiklejate gild | Adventurer's Guild |
| Marnie karjatalu | Marnie's Ranch |
| Pierre'i pood | Pierre's General Store |
| Marcello raamatupood | Marcello's Books |

JojaMart jääb JojaMartiks. Salongi ja salooni asemel on tekstis **kõrts**.

### Ametinimed ja muud nimed

| Eesti | Inglise |
|---|---|
| Zuzulinna ekspress | The Zuzu City Express |
| Professor Tigu | Professor Snail |
| Võlur | Wizard |
| Kääbus | Dwarf |
| härra Qi | Mr. Qi |
| härra Lewis | Mr. Lewis |
| härra Morris | Mr. Morris |
| doktor Harvey | Dr. Harvey |
| Kastmekuninganna | Queen of Sauce |
| Joja korporatsioon | Joja Corporation |
| JojaMais | JojaCorn |
| Jaad | Jade |
| Gurmaan | Gourmand |

Peod on samuti tõlgitud: Egg Festival on Munapüha, Flower Dance on Lilletants, Feast of the
Winter Star on Talvetähe pidu ja ülejäänud peod käivad sama moodi.
## Tõlked gitis ja paki ise ehitamine

Pakis olev eestikeelne tekst on hoidlas kaustas `data/translations/` (issue #64): iga rea kohta
eestikeelne tekst, kes selle tegi (`source`) ja ingliskeelse algrea räsi (`en_hash`). Mängu enda
teksti (inglise ega ametlikke tõlkeid) seal ei ole. Oma mängu failidest saab sama paki ehitada nii:

```
uv run python -m sdvet.extract ~/sdvet/content-unpacked minu.db
uv run python -m sdvet.import_translations minu.db --report import-report.md
uv run python -m sdvet.build --db minu.db --groups ui,items,dialogue,events,mail,maps,other --out "pack/[CP] Eesti keel"
```

Kui mängu ingliskeelne rida on vahepeal muutunud, imporditakse tõlge **aegununa** (stale): seda ei
saadeta pakki (mäng näitab inglise teksti), raport loetleb need ja ülevaatustööriista filter
„Stale import“ näitab neid, kuni keegi rea uuesti salvestab. Koordinaator uuendab ekspordi pärast
igat ülevaatusringi käsuga `uv run python -m sdvet.export_translations` (CI kontrollib vormingut:
`--check`). Mängu uuenduse järel näitab `uv run python -m sdvet.update_check --content UUS_SISU`,
millised read, pildialad ja fondid muutusid; vaata [notes/game-update-safety.md](notes/game-update-safety.md).
Kogu töö andmebaas (kõik mustandid, ülevaatused ja hinded, ilma mängu tekstita) on eraldi harus
`db-backup`, mida kunagi main-i ei liideta; seda uuendab `uv run python tools/backup_db_branch.py --push`.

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
- [Font Smasher](https://github.com/ichortower/FontSmasher) (autor **ichortower**, MIT) joonistab
  lisatähed. Tähtede š ž Š Ž „ “ ” … – pildid on tehtud Stardew Valley fontidest © ConcernedApe.
  Need luuakse mängu failidest kohapeal ja neid repos ei hoita.
