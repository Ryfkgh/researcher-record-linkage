"""Name pairs from past review work that must keep linking (or must keep NOT linking).

When a review turns up a new recurring pattern, it is added here so the next run catches it
automatically instead of sending it to the queue again.
"""
import csv

import pytest

from linkage.match import classify, score

HR = [
    # staff_id, family, given, native, english, former, dob, dept
    ("S1", "Chang", "Chih-hao", "张志豪", "", "", "1980-01-01", "PHY"),
    ("S2", "Chan", "Tai Man", "陈大文", "Kevin", "", "1981-01-01", "MED"),
    ("S3", "Nguyen", "Van Hung", "Nguyễn Văn Hùng", "", "", "1982-01-01", "ECO"),
    ("S4", "Lee", "Min-jun", "", "", "", "1983-01-01", "EDU"),
    ("S5", "Au Yeung", "Ka Ming", "欧阳家明", "", "", "1984-01-01", "BIO"),
    ("S6", "Zeng", "Guofan", "曾国藩", "", "", "1985-01-01", "CHM"),
    ("S7", "Walker", "Katherine", "", "", "Doyle", "1986-01-01", "LAN"),
    ("S8", "Wang", "Wei", "王伟", "", "", "1987-01-01", "CSC"),
]

CASES = [
    # printed name, affiliation, expected staff (None = must not auto-link)
    ("Chih-Hao Chang", "Department of Physics, HVU", "S1"),
    ("Zhihao Zhang", "Department of Physics, HVU", "S1"),             # pinyin from the characters
    ("Chang Chih-hao", "Physics, Harbourview University", "S1"),
    ("Kevin Chan", "School of Medicine, HVU", "S2"),                   # English name
    ("Kevin Tai-Man Chan", "School of Medicine, HVU", "S2"),
    ("Chen Dawen", "School of Medicine, HVU", "S2"),                   # Mandarin reading of a Cantonese name
    ("Hung Van Nguyen", "Economics, HVU", "S3"),                       # Vietnamese order moved for Western print
    ("Nguyễn Văn Hùng", "Economics, HVU", "S3"),
    ("Min-Jun Yi", "Faculty of Education, HVU", "S4"),                 # Korean surname variant
    ("Ka-Ming Au Yeung", "School of Life Sciences, HVU", "S5"),        # two-word surname
    ("Ouyang Jiaming", "School of Life Sciences, HVU", "S5"),
    ("Ceng Guofan", "Chemistry, HVU", "S6"),                           # everyday reading of a polyphonic surname
    ("Katherine Doyle", "School of Languages, HVU", "S7"),             # former (birth) family name
    ("Kate Walker", "School of Languages, HVU", "S7"),                 # nickname
    ("Wei Wang", "Northgate University", None),                        # namesake at another institution
]


@pytest.fixture(scope="module")
def classified(tmp_path_factory):
    d = tmp_path_factory.mktemp("run")
    cols = ["staff_id", "family_name", "given_name", "name_native", "preferred_english_name",
            "former_family_name", "date_of_birth", "department_code", "staff_type", "start_date",
            "end_date", "orcid", "email"]
    with open(d / "hr_staff.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in HR:
            w.writerow(list(r) + ["academic", "2010-01-01", "", "", f"{r[0].lower()}@hvu.example"])
    with open(d / "research_outputs.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["record_id", "output_id", "author_position", "author_name", "affiliation", "orcid",
                    "email", "pub_date"])
        for i, (name, aff, _) in enumerate(CASES):
            w.writerow([f"R{i}", f"O{i}", 1, name, aff, "", "", "2024-03-01"])
    pairs, hr, b = score(d, 1)
    return classify(pairs, hr, b).set_index("record_id")


@pytest.mark.parametrize("i,case", list(enumerate(CASES)), ids=[c[0] for c in CASES])
def test_case(classified, i, case):
    name, _, expected = case
    row = classified.loc[f"R{i}"]
    if expected is None:
        assert row.outcome != "auto_link"
    else:
        assert row.outcome == "auto_link" and row.staff_id == expected, (row.outcome, row.candidates)
