# Evaluation against ground truth

The generator wrote down who every author record really is (`truth/`). The pipeline never reads it; this script compares the pipeline's final links with it. A *staff record* is an author record that belongs to someone on the HR register.

## Overall

| run | method | links | precision | recall (staff records) | wrong links |
|---|---|---|---|---|---|
| 1 | Naive exact name | 1997 | 85.0% | 65.0% | 300 |
| 1 | This pipeline | 2521 | 98.4% | 95.0% | 40 |
| 2 | Naive exact name | 2263 | 84.8% | 65.8% | 345 |
| 2 | This pipeline | 2812 | 98.4% | 95.0% | 44 |

## Recall by name origin (run 2)

Share of staff records linked to the right person.

| origin | Naive exact name | This pipeline | records |
|---|---|---|---|
| Mainland Chinese | 79.5% | 94.3% | 806 |
| Hong Kong | 64.9% | 96.6% | 610 |
| Taiwanese | 76.5% | 93.5% | 230 |
| Vietnamese | 43.3% | 95.2% | 208 |
| Korean | 59.2% | 96.2% | 130 |
| Western | 57.8% | 94.6% | 931 |

![recall by origin](figures/recall_by_origin.png)

## Where the remaining errors are (run 2)

**Wrong links: 44.** By type of author: student 44. Students who share a staff member's name *and* department look identical to that staff member without an ORCID; the generator plants a few such pairs on purpose.

**Open queue: 136** records, of which 98 are staff. These are left for a person, with a suggested link where one exists.

**Staff records neither linked nor open: 49.** By how the name was printed:

| print style | records |
|---|---|
| initial | 12 |
| unmodelled_spelling | 9 |
| comma_initials | 8 |
| initials_hyphen | 8 |
| initials | 6 |
| first_middle_family | 6 |

`unmodelled_spelling` are Hokkien/Teochew and legacy spellings (Tan, Lim, Tchang...) that the reference tables deliberately do not contain, to show what happens when real data holds a spelling nobody anticipated: the record is not linked rather than linked wrongly.
