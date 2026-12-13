# Incident questionnaire: protocol

**Goal:** test, in a way that cannot flatter the chart, whether the project's fixed indicator set can tell
windows of a person's life that had *more* reportable incidents from matched windows that had *fewer*.
Each person answers **Correct / Not correct / Unsure** about concrete statements.

## What the respondent sees
44 statements like "You started a new job ... in this period (an offer letter, contract or payslip would show it)",
each with a 120-day window (e.g. 2019-08-17 to 2019-12-14). Nothing says which windows the chart marks as
"high". Statements cover: employment change, education, relationship milestone, relocation, foreign travel,
property, and financial gain. There are deliberately **no questions** about death, illness, accidents, divorce,
pregnancy or financial ruin.

## Why it is built this way
| Problem | Defence |
|---|---|
| Respondent being generous to "predicted" windows | **Blinded**: arms are hidden in a sealed key; every statement has identical form |
| Age/life-stage confound (people change jobs at 25, not 55) | **Matched pairs**: both windows come from the same ~16-month block |
| Choosing the favourable windows after seeing answers | **Pre-registered**: arms are fixed by the chart; the file carries a SHA-256 commitment, verified at analysis |
| Many tests, one lucky | **One primary test**; per-category results are secondary and Holm-corrected |
| Faulty memory | **4 repeated questions**; low agreement raises a flag; "Unsure" is allowed |
| Order effects | Pair members and repeats are kept at least 5 positions apart; order is not correlated with arm (tested) |
| Reading the key early | Key is encrypted; the reveal key is stored separately (honour-system deterrent, not a lock) |

**Primary test:** among pairs with two definite answers, count pairs where the chart-high window was Correct
and its matched low window was Not correct (favouring the chart) against the reverse; one-sided exact sign test,
alpha 0.05. Concordant pairs and pairs with an "Unsure" are excluded.

## How to run it
```
python -m rishidrishti.validation.questionnaire_cli make --birth 1990-06-15T12:00 --lat 28.6139 --lon 77.2090 \
     --tz Asia/Kolkata --categories employment_change travel relocation property marriage_or_relationship --out q_alice
```
1. Copy `COMMITMENT.txt` to somewhere timestamped (email it to yourself or a friend) **before** giving out the form.
2. Move `reveal.key.txt` out of the folder (a friend, a password manager). Do not open `key.sealed` yet.
3. Give `questionnaire.html` to the respondent. It works offline in any browser, saves progress locally, and
   unlocks "Download my answers" only when every question is answered. Save the downloaded file as
   `responses.json` in that folder.
4. After answers exist, run `... questionnaire_cli analyse --sets q_alice q_bob --reveal <key_alice> <key_bob>`.

No birth details are written to any output file (checked by a test).

## How many people do you need? (exact power, not guesswork)
Power of the primary test, with ~20 pairs per person, if the respondent is correct with probability P_high on
high windows and P_low on low windows:

| Pairs | 85% vs 15% (extreme) | 60% vs 40% (moderate) | 45% vs 35% (small) |
|---|---|---|---|
| 9 | 0.83 | 0.07 | 0.03 |
| 20 | 1.00 | 0.23 | 0.09 |
| 40 | 1.00 | 0.47 | 0.17 |

**Honest reading:** one person can only reveal an enormous effect. Reliably detecting a moderate effect needs
well over 100 matched pairs, i.e. **many people** (each contributes ~10-20 pairs). A "not significant" result
from one or two people means *nothing can be concluded*, not that there is no effect. The analysis says so.

Minimum discordant pairs needed to reach p <= 0.05: 5 pairs needs all 5; 10 needs 9; 20 needs 15 (75%); 40 needs 26 (65%).

## What a significant result would and would not mean
It would mean: in these people's self-reports, windows the *fixed convention-based indicator set* scored high had
more incidents than matched low windows. It would **not** show that planets cause events, that classical rules
are correct (the indicator set is a convention, not verified scripture), or that the chart can predict a *future*
event: this tests past windows only. A prospective follow-up (the forecast log) would be the next step.

## Known weaknesses
- Self-report and memory errors; documents beat recall. Respondents may infer what is being tested.
- The statements are general (any job change counts); busy periods of life produce more of every incident, which the
  matching only partly controls.
- Categories in one person reuse the same windows, so they are not independent.
- The honour-system key separation can be defeated by a determined user.
- The validator is tested on simulated respondents; no real person has used it yet.
