# Knowledge base policy (Phase 3)

## What exists
- `knowledge/models.py`: `Source`, `Citation`, `Edition`. Integrity is enforced by validators and tests:
  quoted text requires a locator; `verified` requires locator + text (citation) or an edition (source);
  a verified citation cannot point at an unverified source (registry check).
- `rules/schema.py`: declarative rule + condition DSL (JSON-serialisable, no executable code).
- `rules/evaluator.py`: three-valued (true / false / undecidable) evaluation with a full trace tree.
- `rules/engine.py`: runs all rules, reports fired / not fired / undecidable, declared conflicts and
  opposing-valence conflicts within a domain. It never merges rules into one verdict.
- `knowledge/registry.py`: cross-record validation and deterministic lexical retrieval (TF-IDF style).
- `knowledge/data/seed_rules.json`: 6 example rules (4 original + BPHS-definition versions of Gaja Kesari
  and Kemadruma; see below).

## What does NOT exist (honest status)
- **No scripture text is bundled.** No Sanskrit, transliteration or translation, and no verse numbers.
  I cannot reliably recall exact verses or chapter numbers, and the spec forbids inventing them.
- **All 6 seed rules are `unverified`.** Three (`yoga.gaja_kesari.v1`, `yoga.kemadruma.v1`,
  `yoga.budha_aditya.v1`) cite a placeholder source ("secondary, unspecified") with no locator and
  confidence `none`: commonly repeated definitions, *not* shown to come from any classical text. Three
  (`yoga.gaja_kesari_bphs.v1`, `yoga.kemadruma_bphs.v1`, `yoga.hamsa.v1`) carry a locator into an OCR text of
  BPHS (source `bphs_ocr_unverified_edition`, no edition recorded, confidence `low`). That locator is a pointer,
  **not a verification**: the OCR's translator is unknown, its numbering may differ from any printed edition,
  and no one has checked it against a book. No quoted text is stored. The two `_bphs` rules differ from the
  popular ones (they are stricter), and where the text is silent they use documented project conventions
  (see each rule's `notes`). Wording is conditional and `evidence_status` is `untested`.
- Search indexes a rule's name, domain and interpretation, not its `notes`, so careful caveats do not lower
  its ranking.
- Declared "contradicts" links between seed rules are the project's own tension flags for the auditor;
  no text is claimed to say so.
- Retrieval is lexical only; a dense-vector index (and a Sanskrit-aware tokenizer) is PLANNED.
- The condition DSL has 11 operators. Not yet supported: orb-based conjunction, aspects (drishti) as
  conditions, varga-chart conditions, transit conditions, house-lord *dignity*, yoga cancellation
  graphs (Bhanga). These are PLANNED; a rule needing them cannot be encoded yet.
- `confidence` is qualitative and `not_assessed`; `evidence_status` may only be changed by Phase 5.

## How to add a verified rule (human workflow)
1. Obtain a lawful copy of a specific edition (public domain, licensed, or your own copyrighted copy
   that you do not redistribute). Record `Edition` and `legal_status`; set source `verified` only after
   checking the edition details yourself.
2. For each rule, check the verse in that edition. Fill `locator`, and the text fields you actually have;
   do not paste copyrighted text you may not redistribute (`copyrighted_not_bundled`: keep locator only).
3. Set citation `verification: verified` only after steps 1-2. Add `alternative_interpretations`
   where other commentators/schools differ.
4. Add tests. The registry will reject inconsistent records.

## The seed rules have low discriminating power
E.g. Sun-Mercury same-sign conjunction occurs in a large fraction of charts. Any rule that fires for a
big share of people cannot, by itself, distinguish outcomes; Phase 5 must measure this against base
rates before any rule is described as informative.
