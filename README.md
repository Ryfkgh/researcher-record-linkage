# Researcher record linkage: HR register to research outputs

This project matches the authors on a university's research outputs to its HR staff register when names are
printed in many romanisations: Chinese (pinyin, Wade-Giles, Hong Kong Cantonese), Vietnamese, Korean and Western.
It also includes the parts of the job that come after the match: an exception queue worked by written rules,
a log of every decision with its reason, issues sent back to the people who own each source, and a monthly
reconciliation that explains every link that changed.

This is a portfolio project on **synthetic data** for a fictional university (Harbourview University, HVU). It is
not client work, and no real person's records are used.

![Recall by name origin: naive exact-name matching against this pipeline](output/figures/recall_by_origin.png)

## Why exact name matching fails here

The HR register is the authoritative side. It often holds the name in Chinese characters or with Vietnamese
diacritics. A publication only carries the string the journal printed, for example:

| HR register | Printed on papers as |
|---|---|
| 张志豪 · Chang, Chih-hao (Taiwan) | Chih-Hao Chang · Chang Chih-hao · Chihhao Chang · C.-H. Chang · **Zhihao Zhang** |
| 陈大文 · Chan, Tai Man · "Kevin" (Hong Kong) | Tai-Man Chan · Kevin Chan · Kevin Tai-Man Chan · T. M. Chan · **Dawen Chen** |
| Nguyễn Văn Hùng | Hung Van Nguyen · Van Hung Nguyen · Nguyen Van Hung · Hung Nguyen · Nguyen, V. H. |
| Lee, Min-jun | Min-Jun Lee · Minjun Lee · M.-J. Lee · **Min-Jun Yi** · **Rhee** Minjun |
| 曾国藩 · Zeng, Guofan | Guofan Zeng · **Ceng** Guofan (everyday reading of a surname character with two readings) |
| Walker, Katherine (born Doyle) | Katherine Doyle (before 2024) · Kate Walker · K. Walker |

The bold ones share almost no letters with the HR record. Many different people also print identically:
"Wei Wang" at HVU and "Wei Wang" at another university, or 黄 and 王, which are both *Wong* in Hong Kong.

## Approach

Instead of guessing what a printed string "really" is, the pipeline works from the authoritative record. It
**generates every plausible spelling from the HR record** and looks the printed tokens up against them.

1. **Key expansion** ([`keys.py`](src/linkage/keys.py)). From 张志豪 it derives *zhang / chang / cheung* and
   *zhihao / chihhao / zhi+hao*. The Wade-Giles step is a rule-based converter
   ([`romanize.py`](src/linkage/romanize.py), unit-tested against standard romanisation tables). Hong Kong and Taiwan surname spellings, Korean
   surname groups and English nicknames come from reference tables in [`reference/`](reference/).
   Vietnamese names get all three name orders, with or without the middle name.
2. **Blocking in SQL** ([`sql/candidates.sql`](sql/candidates.sql), DuckDB). There are three paths:
   - family-name key;
   - typo-tolerant family name (Jaro-Winkler ≥ 0.9) when the given name agrees exactly;
   - ORCID or e-mail.

   The identifier path creates candidates even when the name matches nothing, so conflicts become visible.
3. **Scoring** ([`match.py`](src/linkage/match.py)). The score is a sum of evidence weights, roughly log-odds:
   given-name agreement (exact / fuzzy / initials), affiliation, department, publication date against
   employment dates, and ORCID (validated with its ISO 7064 check digit) or e-mail. Each record is then
   linked automatically, sent to the exception queue, or left unlinked.
4. **Exception review** ([`review.py`](src/linkage/review.py)). Eight written rules settle what they can.
   Everything else stays open for a person, and every decision goes to `decisions.csv` with its rule and a
   one-line rationale.
5. **Checks and reconciliation** ([`checks.py`](src/linkage/checks.py), [`reconcile.py`](src/linkage/reconcile.py)).
   - Before matching: row counts against last month, records that disappeared, and drift in the department
     reference.
   - After matching: every record whose outcome changed gets a cause found by diffing the inputs, and an
     audit-log entry with the old value, the new value and the cause.

| Rule | Exception | Decision |
|---|---|---|
| R1 | Same person under two staff IDs (rehire) | Link to the ID whose employment covers the publication date; report the duplicate to HR |
| R2 | ORCID fails its check digit | Ignore the ORCID; link only if the rest of the evidence is decisive |
| R3 | ORCID/e-mail and printed name point to different people | Never link; send to the research office |
| R4 | Two staff fit equally | Leave open; co-authorship is shown as a hint only |
| R5 | Weak evidence, but the candidate has co-published with the other HVU authors | Link |
| R6 | Initial only ("J. Wright"), but the only such staff member in that department | Link |
| R7 | Full name match but no affiliation | Leave open with a suggested link |
| R8 | Anything weaker | Leave unlinked; re-test next run |

## Results

There are two monthly runs. The second one adds new publications, new hires and leavers, HR corrections, a
married-name change, and a department merger. The figures below are for run 2: 1,237 staff and 5,967 author
records, of which 2,915 belong to staff. The rest are co-authors from elsewhere, students and namesakes.

| | Naive exact name | This pipeline |
|---|---|---|
| Precision of links | 84.8% | **98.4%** |
| Staff records linked to the right person | 65.8% | **95.0%** |
| Wrong links | 345 | 44 |

- **Recall is even across name origins:** 93.5–96.6% for every group, compared with 43–80% for exact matching.
  The naive baseline does worst on Vietnamese names (43%) because their word order moves.
- **Every author record has an outcome:** 2,595 linked automatically, 217 linked by a review rule,
  136 open for a person, and 3,019 not linked (mostly co-authors from other institutions).
- **All 44 wrong links are students.** Each shares a name *and* a department with a staff member, so the
  printed record cannot tell them apart without an ORCID. The generator plants a few of these pairs on purpose.
- **49 staff records are neither linked nor queued.** Most are initials-only names with no affiliation. Nine
  use spellings the reference tables deliberately do not contain (Hokkien *Tan* and *Lim*, legacy *Tchang*).
  These show what happens with a spelling nobody anticipated: the record is not linked, rather than linked
  wrongly.

Full numbers: [`output/evaluation.md`](output/evaluation.md). Monthly reports:
[run 1](output/run1/quality_report.md), [run 2](output/run2/quality_report.md).

### What the monthly reconciliation caught

Between run 1 and run 2, 621 records were new and 6 existing records changed outcome. All 6 have a cause, and
none is unexplained:

- **Married name.** Three of one researcher's papers printed under her new name became linkable once HR
  recorded the change and kept her birth name as a former name.
- **HR typo fixed.** One open record linked after HR corrected a misspelt given name. The other five
  corrections changed no outcome: those papers were already linked by the typo-tolerant match, or stayed open
  for other reasons.
- **Department merger removed a distinguishing feature.** "Ada Wong" on a 2024 paper from the School of
  Mathematics had been linked to 黄家文 (Wong, Mathematics) and not to 王海婷 (Wang, Computing). Both use the
  English name Ada, and 王 is also *Wong* in Hong Kong. Once Computing and Mathematics merged into one school,
  the department no longer separated them, and the record moved to the open queue.

  **Recommendation:** compare against the department the person was in *on the publication date*, which needs
  effective-dated department history from HR.
- **Source correction.** The research office added an ORCID to an unlinked record printed as "Larua B. Turner".
  The ORCID points to a staff member whose name does not match that spelling (a typo for Laura), so the record
  went to the open queue as an identifier conflict instead of being linked silently.

The report also lists issues for each source owner:

- for HR: 12 possible duplicate staff IDs, and 5 active staff still on a retired department code;
- for the research office: 24 identifier conflicts and 4 ORCIDs that fail their check digit.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run_all.sh        # generate data, run both months, evaluate, run the 45 tests (about 20 seconds)
```

Outputs per run go to `output/runN/`:

| File | Contents |
|---|---|
| `links.csv` | Final links: record, staff ID, score and method |
| `exceptions.csv` | The exception queue |
| `decisions.csv` | Every review decision, with its rule and rationale |
| `source_issues.csv` | Issues to send back to HR or the research office |
| `completeness.csv` | Row counts and changes against last month |
| `reference_changes.csv` | Changes to the department reference |
| `movements.csv` | Run 2 only: every record whose outcome changed, with its cause |
| `audit_log.csv` | Run 2 only: old value, new value and cause for each changed link |
| `quality_report.md` | The monthly report |

The run is deterministic: the same seed gives byte-identical outputs.

## Layout

```
src/linkage/     romanize, keys, match, review, checks, reconcile, report, evaluate, pipeline, generate
sql/             candidate generation (DuckDB)
reference/       surname romanisations, Korean surname groups, nicknames, institution aliases,
                 department reference v1 and v2 (the merger)
data/run1, run2  the two synthetic sources as the pipeline sees them
truth/           who each record really is; read only by evaluate.py
tests/           romanisation unit tests and regression cases from past review work
```

## Limitations, stated plainly

- **The data and the matcher share knowledge.** The generator and the matcher both encode the same
  romanisation conventions, so recall here is an upper bound. Real data will contain spellings neither side
  anticipated. The deliberately unmodelled spellings show how that fails: the record is left unlinked, not
  linked wrongly.
- **The rules were adjusted after looking at results.** The weights were set before the first run, but two
  rules were changed after checking them against the ground truth on these same data. R4 used to auto-link on
  co-authorship and was right 1 time in 3; R7 used to drop records instead of queueing them. The numbers above
  are therefore somewhat optimistic.
- **Some cases need a person.** Same name, same department and no ORCID cannot be separated from the printed
  record alone. The pipeline's answer is to queue these, not to guess. The report's standing recommendation is
  to collect ORCIDs.
- **The ORCID iDs are synthetic.** They are well formed but sit in the `0000-0000-…` block, which ORCID has never
  issued, so none can point to a real researcher.
- **The names are synthetic.** They are assembled at random from common surnames and given-name characters, so
  any resemblance to a real person is coincidental.
