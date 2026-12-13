# Where to get the classical texts (and how to use them safely)

## 0. What was actually downloaded and checked (read this first)
Five OCR plain-text files are in `data/source_texts/<archive-id>/ocr.txt`, each with a `PROVENANCE.json`
(URL, SHA-256, download time, inspection notes). **They are OCR text of scans, not verified editions.**
Nothing here has been checked against a printed book; the OCR has errors (e.g. "Y og", "G rah").

| Folder | What it is | Status |
|---|---|---|
| `BrhatParasaraHoraSastra` | English BPHS, chapters `Ch. N.` with numbered verse ranges (~674 KB) | usable; translator/edition **not stated** in the OCR |
| `brihat-parashara-hora-sastra` | same book, different OCR run (has a contents list) | usable; Ch. 75 matches the file above |
| `001-brihat-parasara-hora-english` | BPHS in a **different wording** ("O venerable Maharishi") | usable, but **do not mix its numbering** with the two above |
| `dli.csl.3569` | Brihat Samhita, English, Subrahmanya Sastri & Ramakrishna Bhat, Bangalore 1947 | usable; clean title page |
| `dli.bengal.10689.17955` | Burgess, *Surya-Siddhanta* translation, New Haven 1860 | usable; astronomical, not predictive |

Two leads were **rejected after downloading**: the item labelled "Jaimini Sutras" (`sacredbooksofthehindus...vol10`)
is the *Purva Mimamsa Sutras* (ritual-duty philosophy, Ganganath Jha, 1916), **not astrology**; and the 1885
Chidambaram Iyer Brihat Samhita file has **unreadable OCR** (Devanagari symbols, no text). Both were deleted.
There is **still no usable Jaimini Sutras (astrological) or Aryabhatiya verse text**.

### What searching the BPHS text showed about the project's seed rules
These are line-referenced findings from `BrhatParasaraHoraSastra/ocr.txt`; they are **not yet
human-verified citations** and the translation's numbering is as printed in that OCR.

| Seed rule | In BPHS (this translation)? | Does the seed rule match? |
|---|---|---|
| Hamsa yoga | Ch. 75, v. 1-2 (Panchmahapurusha: own/exaltation sign + kendra from lagna) | **Yes** for the definition. The text's *effects* describe physical features and lifespan; my seed rule's "respected standing" is a paraphrase of mine, not this text |
| Kemadruma | Ch. 37, v. 11-13 ("Kema Drum Yog") | **No.** BPHS: no graha (except Sun) *with* the Moon, or in the 2nd/12th from it, **or in a kendra from the lagna**. My seed rule omits "with the Moon" and treats the kendra occupant as a *cancellation*; BPHS makes it part of the definition |
| Gaja Kesari | Ch. 36, v. 3-4 ("Gaj Kesari Yog") | **No, and it is looser.** BPHS: Jupiter in a kendra from the lagna **or** the Moon, **and** conjunct/aspected by a benefic, **and** not debilitated, combust, or in an enemy sign (these are *conditions*, not weakening exceptions). The seed rule fires in cases BPHS says the yoga is absent |
| Budha-Aditya | **Not found.** A name search found nothing; it may be absent from BPHS or spelled differently by the OCR | cannot be sourced to BPHS from this evidence |

**Status after re-encoding (done):** the project now has `yoga.gaja_kesari_bphs.v1` and
`yoga.kemadruma_bphs.v1`, written to the OCR'd BPHS wording above. The old short forms stay as
`yoga.gaja_kesari.v1` / `yoga.kemadruma.v1`, renamed "popular definition, NOT the BPHS definition", and the two
pairs are both reported when both fire, so the difference is visible instead of hidden. `yoga.hamsa.v1` now
carries the locator `ch. 75, v. 1-2 (OCR numbering)`; Budha-Aditya stays unsourced. **All of these remain
unverified:** the locators come from an OCR of unknown edition and have not been checked against a printed
book. The new rules rely on project conventions where the text is silent, listed in each rule's `notes`
(for example: only the Sun is excluded in Kemadruma, so the nodes count as occupants; "joined" means same sign;
the benefic/malefic split and the waxing/waning Moon follow BPHS ch. 3 as printed in the OCR).
Because they are stricter, the BPHS versions fire less often than the popular ones.

Lesson: a search by name failed on the first try ("Gaja" vs the text's "Gaj", plus stray OCR spaces), so
"not found" is weak evidence. These seed rules need re-encoding to the text before any is marked verified.

**Everything below this line is the original lead list, written before the downloads.** Where it conflicts
with section 0, section 0 is correct.

---

Everything below was found by searching live catalogues. **Titles and identifiers can change.** Treat
each item as a lead to inspect, not a verified source.

## 1. Which text, for what
| Text | Kind | Why it matters here |
|---|---|---|
| **Brihat Parashara Hora Shastra (BPHS)** | horoscopic (predictive) | the main source for most rules in this project (yogas, dignities, dashas, aspects) |
| **Brihat Samhita** (Varahamihira) | mixed (astronomy, omens, some horoscopy) | Varahamihira's work; useful for Mode D and for the history of the tradition |
| **Jaimini Sutras** (*Jaimini Upadesa Sutras*) | horoscopic | needed only if you want Jaimini techniques (rashi drishti, karakas) |
| **Aryabhatiya** | siddhanta (astronomy) | the mathematical astronomy side; not predictive |
| **Surya Siddhanta** | siddhanta (astronomy) | calendar/ayanamsha background; not predictive |

**Watch out for a common mix-up:** "Jaimini" also names the author of the *Purva Mimamsa Sutras*, a
philosophy text that has nothing to do with astrology. Many catalogue hits for "Jaimini" are that text.
The astrological one is the *Jaimini Sutras* / *Jaimini Upadesa Sutras*. Check the title page.

## 2. Leads found (Internet Archive, archive.org)
Open `https://archive.org/details/<identifier>` for each.

**Brihat Parashara Hora Shastra**
- `BrhatParasaraHoraSastra`, `BrihatParasharaHoraSastraVedicAstrology` (both uploaded 2017, user "SUVRATSUT")
- `brihatparasharahorashastraeffectsof` ("Effects of", 1998)
- `brihat-parashara-hora-sastra` (listed as "by Rishi Parashara")
- `001-brihat-parasara-hora-english`
- `hpyq-brihat-parashara-hora-shastram-by-parashara-praudh` (Sanskrit with Hindi commentary, Banaras 1952)
- `xpnh_brihat-parashara-hora-shastra-purva-uttara-khanda-subodhini-shridhar-jatash...` (Sanskrit/Hindi, Mumbai 1899)
- `SxHs_brihat-parashara-hora-shastram-of-pt.-tara-chandra-shastri-with-hindi-tika-by-pt...`

**Brihat Samhita**
- `dli.csl.3569` - "Varahamihira's Brihat Samhita", Subrahmanya Sastri & Ramakrishna Bhat, 1947
- `brihatsamhitaenglishtranslationchidambaramiyerwithappendix1885_432_w` - Chidambaram Iyer's English translation (1885)
- `brihatsamhitaenglishtranslationchidambaramiyersatgurupublications_567_i`
- `txlp-brihat-samhita-daivagna-lakshanam-ravichandrachara` (Sanskrit, ed. Shyamadev Mishra, 2015)

**Surya Siddhanta**
- `dli.bengal.10689.17955` and `suryasiddhantaebenzerburgess1860_588_E` - Burgess's 1860 English translation
- `in.ernet.dli.2015.46927` - Wilkinson's 1861 translation

**Aryabhatiya**
- a catalogue hit for Agathe Keller's study of Bhaskara I's commentary (`expoundingmathematicalseedtransofbhaskaraionmathematicalchapteraryabhatiyaagathekellervol1_527_b`). That is a modern scholarly work, **not the verse text itself**. Search for a translation by Walter Eugene Clark (1930) or Kripa Shankar Shukla; I did not confirm a copy.

**Jaimini Sutras (astrological)**
- `sacredbooksofthehindusvol10jaiminisutraspart1ganganathajha_202002` is labelled "Jaimini Sutras", but I **could not confirm whether it is the Mimamsa or the astrological text** (the Sacred Books of the Hindus series published both). Open it and check before use.

Other places to look: **GRETIL** (`gretil.sub.uni-goettingen.de`, Sanskrit e-texts; its Jyotisha section is the `#Jyot` anchor on the main page, and I could not confirm which of these works it holds); the **Digital Library of India** (the `dli.*` identifiers above); **Sanskrit Documents** (`sanskritdocuments.org`); university and Indian government libraries; and print editions from Chaukhamba or Motilal Banarsidass, which are widely used in scholarship.

## 3. Licensing: check before you ingest
- A text being on a website does not make it free to redistribute. The **translations and commentaries are separately copyrighted** from the ancient verses. Burgess (1860), Wilkinson (1861) and Chidambaram Iyer (1885) are old enough that the translations are very likely public domain in most countries, but **copyright rules differ by country; confirm for yours**.
- Modern editions, modern translations and anything uploaded in 2015-2017 with a modern publisher are probably still in copyright. You may read and quote briefly, but should not bundle them into this project.
- This project's schema supports that: set `legal_status` to `copyrighted_not_bundled` and store only the **locator** (chapter/verse) and your own paraphrase, not the quoted text.

## 4. Which edition to choose (a real problem)
BPHS exists in several recensions with **different chapter numbering and different verses**, and some modern English versions are edited or abridged. Pick **one** edition, record it exactly (translator, publisher, year) in the source record, and cite only that edition. Do not mix numbering across editions. If you can read Sanskrit, prefer an edition with the Sanskrit text beside the translation.

## 5. Procedure to make a rule "verified"
1. Choose the edition; record it in a `Source` (translator/editor, publisher, year).
2. For each seed rule, find the verse in that edition **yourself** (or have a reviewer do it).
3. Write the `locator` (e.g. "ch. 36, v. 12" in that edition's numbering) and the text fields you are allowed to store.
4. Only then set the citation to `verified`. The registry rejects inconsistent records.
5. If you cannot find a verse for a rule, **leave it unverified**. A rule many modern books repeat may have no classical source at all. Finding that out is a legitimate result.
6. Tell me the edition and send the verses (or just the locators), and I will add them, wire up the tests, and the rule-audit report will show which rules are now sourced.

## 6. Caution
Some "BPHS" PDFs online are retypeset or reworded, and a few are renamed copies of other books. Check that the verse you cite appears in the printed edition named on the title page.
