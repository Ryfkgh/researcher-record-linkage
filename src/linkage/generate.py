"""Generate the synthetic sources for two monthly runs, plus the ground truth.

Fictional setting: Harbourview University (HVU). Two systems hold the same people:
  * the HR staff register (authoritative names, often with the name in Chinese
    characters or Vietnamese with diacritics), and
  * an export from the research-information system: one row per author per
    publication, with the name as it was printed on the paper.

Nothing here is real data. Names are assembled at random from common surnames and
given-name characters, so any resemblance to a real person is coincidental.
The matcher never reads `truth/`; it is only used to score the matcher afterwards.
"""
from __future__ import annotations

import csv
import random
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

from .romanize import hanzi_to_pinyin, pinyin_to_wade_giles, surname_pinyin

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261205
RUN1_DATE = date(2026, 10, 31)
RUN2_DATE = date(2026, 11, 30)
PUB_START = date(2019, 1, 1)

# --------------------------------------------------------------------------- #
# Name pools (generator side)
# --------------------------------------------------------------------------- #

def _load_surnames() -> list[dict]:
    with open(ROOT / "reference" / "surname_romanisations.csv", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


CN_GIVEN_CHARS = list("伟芳娜敏静丽强磊军洋勇艳杰涛明超秀霞平刚桂英华建国志文斌浩宇欣怡梓轩子涵雨晨思佳嘉琪俊杰晓鹏海燕玉兰飞云龙凯丹宁婷慧颖")
HK_GIVEN = [("家", "Ka"), ("伟", "Wai"), ("文", "Man"), ("明", "Ming"), ("志", "Chi"), ("国", "Kwok"),
            ("小", "Siu"), ("宜", "Yee"), ("海", "Hoi"), ("子", "Tsz"), ("嘉", "Ka"), ("俊", "Chun"),
            ("健", "Kin"), ("浩", "Ho"), ("美", "Mei"), ("玲", "Ling"), ("欣", "Yan"), ("敏", "Man"),
            ("婷", "Ting"), ("颖", "Wing"), ("诗", "Sze"), ("晓", "Hiu"), ("永", "Wing"), ("德", "Tak"),
            ("达", "Tat"), ("强", "Keung"), ("华", "Wah"), ("光", "Kwong"), ("雅", "Nga"), ("丽", "Lai"),
            ("振", "Chun"), ("耀", "Yiu"), ("锦", "Kam"), ("秀", "Sau"), ("宝", "Po"), ("天", "Tin"),
            ("思", "Sze"), ("卓", "Cheuk"), ("朗", "Long"), ("晴", "Ching"), ("泽", "Chak"), ("静", "Ching")]
ENGLISH_NAMES = ["Kevin", "Alan", "Eric", "Jason", "Vincent", "Raymond", "Tony", "Peter", "Kelvin", "Ivan",
                 "Grace", "Cindy", "Winnie", "Joyce", "Vivian", "Amy", "Karen", "Irene", "Sharon", "Ada"]
VN_FAMILY = [("Nguyễn", 38), ("Trần", 11), ("Lê", 9), ("Phạm", 7), ("Hoàng", 5), ("Huỳnh", 4), ("Phan", 4),
             ("Vũ", 4), ("Võ", 3), ("Đặng", 2), ("Bùi", 2), ("Đỗ", 2), ("Hồ", 2), ("Ngô", 2), ("Dương", 2), ("Lý", 1)]
VN_MIDDLE = ["Văn", "Thị", "Đức", "Minh", "Ngọc", "Thanh", "Quốc", "Hữu", "Hoàng"]
VN_GIVEN = ["Hùng", "Dũng", "Lan", "Hương", "Linh", "Tuấn", "Anh", "Minh", "Hải", "Hà", "Thảo", "Trang",
            "Nam", "Phương", "Quang", "Thủy", "Hiếu", "Khoa", "Long", "Bảo", "Huy", "Đức", "Tâm", "Vy"]
KR_FAMILY = {"Kim": ["Kim", "Gim"], "Lee": ["Lee", "Yi", "Rhee"], "Park": ["Park", "Pak", "Bak"],
             "Choi": ["Choi", "Choe"], "Jung": ["Jung", "Jeong", "Chung"], "Kang": ["Kang", "Gang"],
             "Cho": ["Cho", "Jo"], "Yoon": ["Yoon", "Yun"], "Shin": ["Shin", "Sin"], "Han": ["Han"], "Oh": ["Oh"]}
KR_GIVEN = ["Min-jun", "Seo-yeon", "Ji-hoon", "Hye-jin", "Dong-hyun", "Su-bin", "Jae-won", "Eun-ji",
            "Sung-min", "Young-ho", "Ji-woo", "Hyun-woo", "Na-young", "Sang-hoon", "Tae-yang", "Bo-ra",
            "Joon-ho", "Mi-rae", "Kyung-soo", "Ha-eun", "Seung-hyun", "Yu-na", "Chan-wook", "Da-hye"]
WEST_FIRST = ["William", "Robert", "Elizabeth", "Katherine", "Michael", "Thomas", "James", "Richard",
              "Christopher", "Jennifer", "Margaret", "Daniel", "Matthew", "Alexander", "Sarah", "Emma",
              "Laura", "David", "Paul", "Anna", "Sophie", "Lucas", "Marco", "Ingrid", "Claire", "Hannah",
              "Oliver", "Isabel", "Henrik", "Julia", "Stefan", "Rachel", "Patrick", "Nadia", "Simon", "Fiona",
              "Andrew", "Helen", "Mark", "Lucy", "Peter", "Grace", "Tobias", "Elena", "Victor", "Amelia"]
WEST_MIDDLE = ["A", "B", "C", "D", "E", "J", "L", "M", "R", "S"]
WEST_FAMILY = ["Smith", "Brown", "Taylor", "Wilson", "Martin", "Anderson", "Thompson", "White", "Harris",
               "Clarke", "Walker", "Wright", "Robinson", "Hall", "Green", "Evans", "Hughes", "Edwards",
               "Lewis", "Murphy", "O'Brien", "MacDonald", "Müller", "Schmidt", "Rossi", "Dubois",
               "García", "Silva", "Novak", "Kowalski", "Jensen", "Fischer", "Moreau", "Łukasik",
               "Bennett", "Carter", "Doyle", "Fletcher", "Gallagher", "Hartley", "Ingram", "Keane", "Lindqvist",
               "Mercer", "Nolan", "Osborne", "Pearce", "Quinn", "Rahman", "Sutherland", "Turner", "Vaughan",
               "Whitfield", "Young", "Bauer", "Costa", "Dimitrov", "Eriksson", "Ferrari", "Horvath", "Janssen",
               "Kaur", "Laurent", "Petrov"]
NICKNAMES = {"William": "Bill", "Robert": "Bob", "Elizabeth": "Liz", "Katherine": "Kate", "Michael": "Mike",
             "Thomas": "Tom", "James": "Jim", "Christopher": "Chris", "Daniel": "Dan", "Matthew": "Matt",
             "Alexander": "Alex", "Margaret": "Maggie", "Jennifer": "Jen", "Richard": "Rich"}
# Spellings the matcher does NOT know about (Hokkien/Teochew forms, legacy French-era spellings).
# They exist so the evaluation includes misses the reference tables could not have prevented.
UNMODELLED = {"陈": ["Tan", "Tchen"], "张": ["Teo", "Tchang"], "王": ["Ong"], "黄": ["Ng", "Oei"],
              "林": ["Lim"], "吴": ["Goh"], "郑": ["Tay"], "许": ["Koh"], "蔡": ["Chua"], "李": ["Lie"]}
ORIGIN_WEIGHTS = {"cn": 30, "hk": 20, "tw": 8, "vn": 7, "kr": 5, "west": 30}
OTHER_INSTITUTIONS = ["Northgate University", "Eastbay Institute of Technology", "Lakeshore University",
                      "Southgate Medical College", "Pinecrest University", "Westmere Institute"]


@dataclass
class Person:
    person_id: str
    origin: str
    family: str                 # official romanised family name, as HR holds it
    given: str                  # official romanised given name(s)
    native: str = ""            # 汉字 or Vietnamese with diacritics
    english: str = ""           # preferred English name
    fam_hanzi: str = ""
    given_hanzi: str = ""
    sex: str = "F"
    orcid: str = ""
    former_family: str = ""
    extra: dict = field(default_factory=dict)


def orcid_checksum(base15: str) -> str:
    total = 0
    for ch in base15:
        total = (total + int(ch)) * 2
    result = (12 - total % 11) % 11
    return "X" if result == 10 else str(result)


def make_orcid(rng: random.Random) -> str:
    """A well-formed ORCID iD in the 0000-0000-xxxx-xxxx block, which ORCID has never issued,
    so a synthetic iD cannot point at a real researcher."""
    base = "00000000" + "".join(str(rng.randint(0, 9)) for _ in range(7))
    digits = base + orcid_checksum(base)
    return "-".join(digits[i:i + 4] for i in range(0, 16, 4))


class NameFactory:
    def __init__(self, rng: random.Random):
        self.rng = rng
        self.surnames = _load_surnames()
        self.counter = 0

    def _weighted_surname(self) -> dict:
        # Earlier rows are more common surnames: a Zipf-like weight.
        weights = [1 / (i + 3) for i in range(len(self.surnames))]
        return self.rng.choices(self.surnames, weights)[0]

    def new_id(self) -> str:
        self.counter += 1
        return f"P{self.counter:05d}"

    def make(self, origin: str | None = None) -> Person:
        rng = self.rng
        origin = origin or rng.choices(list(ORIGIN_WEIGHTS), list(ORIGIN_WEIGHTS.values()))[0]
        pid = self.new_id()
        sex = rng.choice("FM")
        if origin == "cn":
            s = self._weighted_surname()
            g = "".join(rng.choice(CN_GIVEN_CHARS) for _ in range(rng.choice([1, 2, 2, 2])))
            fam = "".join(surname_pinyin(s["hanzi"])).title()
            given = "".join(hanzi_to_pinyin(g)).replace("ü", "u").title()
            eng = rng.choice(ENGLISH_NAMES) if rng.random() < 0.10 else ""
            return Person(pid, origin, fam, given, s["hanzi"] + g, eng, s["hanzi"], g, sex)
        if origin == "hk":
            s = self._weighted_surname()
            chars = [rng.choice(HK_GIVEN) for _ in range(2)]
            given = " ".join(c[1] for c in chars)
            eng = rng.choice(ENGLISH_NAMES) if rng.random() < 0.45 else ""
            return Person(pid, origin, s["hong_kong"], given, s["hanzi"] + "".join(c[0] for c in chars),
                          eng, s["hanzi"], "".join(c[0] for c in chars), sex)
        if origin == "tw":
            s = self._weighted_surname()
            g = "".join(rng.choice(CN_GIVEN_CHARS) for _ in range(2))
            wg = [pinyin_to_wade_giles(p).replace("ü", "u") for p in hanzi_to_pinyin(g)]
            given = wg[0][0].upper() + wg[0][1:] + "-" + wg[1].lower()
            eng = rng.choice(ENGLISH_NAMES) if rng.random() < 0.25 else ""
            return Person(pid, origin, s["taiwan"], given, s["hanzi"] + g, eng, s["hanzi"], g, sex)
        if origin == "vn":
            fam = rng.choices([f for f, _ in VN_FAMILY], [w for _, w in VN_FAMILY])[0]
            mid = "Thị" if sex == "F" and rng.random() < 0.6 else ("Văn" if sex == "M" and rng.random() < 0.5
                                                                  else rng.choice(VN_MIDDLE[2:]))
            giv = rng.choice(VN_GIVEN)
            from .romanize import strip_accents
            return Person(pid, origin, strip_accents(fam), strip_accents(f"{mid} {giv}"),
                          f"{fam} {mid} {giv}", "", "", "", sex, extra={"vn": (fam, mid, giv)})
        if origin == "kr":
            fam = rng.choice(list(KR_FAMILY))
            giv = rng.choice(KR_GIVEN)
            parts = giv.split("-")
            if rng.random() < 0.3:
                giv = giv.replace("-", "")
            return Person(pid, origin, fam, giv, "", "", "", "", sex, extra={"kr": parts})
        first = rng.choice(WEST_FIRST)
        middle = rng.choice(WEST_MIDDLE) if rng.random() < 0.5 else ""
        fam = rng.choice(WEST_FAMILY)
        return Person(pid, "west", fam, f"{first} {middle}".strip(), "", "", "", "", sex,
                      extra={"first": first, "middle": middle})


# --------------------------------------------------------------------------- #
# How a name gets printed on a paper
# --------------------------------------------------------------------------- #

def _initials(parts: list[str], hyphen: bool) -> str:
    return ("-" if hyphen else " ").join(p[0].upper() + "." for p in parts)


def _cn_parts(p: Person) -> list[str]:
    return [s.replace("ü", "u") for s in hanzi_to_pinyin(p.given_hanzi)]


def _typo(rng: random.Random, name: str) -> str:
    words = name.split()
    idx = [i for i, w in enumerate(words) if len(w) >= 5 and w.isalpha()]
    if not idx:
        return name
    i = rng.choice(idx)
    w = list(words[i])
    j = rng.randrange(1, len(w) - 1)
    w[j], w[j + 1] = w[j + 1], w[j]
    words[i] = "".join(w)
    return " ".join(words)


def print_name(p: Person, rng: random.Random, family: str | None = None) -> tuple[str, str]:
    """Return (printed_name, style_label)."""
    fam = family or p.family
    o = p.origin
    r = rng.random()
    if o in ("cn", "hk", "tw") and p.fam_hanzi in UNMODELLED and rng.random() < 0.03:
        alt = rng.choice(UNMODELLED[p.fam_hanzi])
        return f"{p.given.replace(' ', '-')} {alt}", "unmodelled_spelling"
    if o == "cn":
        parts = [s.title() for s in _cn_parts(p)]
        if p.english and r < 0.35:
            return f"{p.english} {fam}", "english_name"
        options = [
            (f"{p.given} {fam}", "given_family", 45),
            (f"{fam} {p.given}", "family_given", 15),
            (f"{fam}, {p.given}", "comma", 10),
            ("-".join(parts) + f" {fam}", "hyphenated", 8),
            (f"{parts[0][0]}. {fam}", "initial", 8),
            (_initials(parts, True) + f" {fam}", "initials_hyphen", 4),
            (" ".join(parts) + f" {fam}", "spaced_syllables", 4),
            (f"{''.join(hanzi_to_pinyin(p.fam_hanzi)).title()} {p.given}" if p.fam_hanzi in ("曾", "单", "区") else
             f"{p.given} {fam}", "everyday_reading", 3),
        ]
    elif o == "hk":
        parts = p.given.split()
        pin = [s.title() for s in _cn_parts(p)]
        pin_fam = "".join(surname_pinyin(p.fam_hanzi)).title()
        eng = p.english
        options = [
            (f"{' '.join(parts)} {fam}", "given_family", 22),
            (f"{'-'.join(parts[:1] + [x.lower() for x in parts[1:]])} {fam}", "hyphenated", 15),
            (f"{fam} {' '.join(parts)}", "family_given", 10),
            (f"{fam}, {'-'.join(parts)}", "comma", 8),
            (_initials(parts, False) + f" {fam}", "initials", 8),
            (f"{eng} {fam}" if eng else f"{' '.join(parts)} {fam}", "english_name", 18 if eng else 0),
            (f"{eng} {'-'.join(parts)} {fam}" if eng else f"{' '.join(parts)} {fam}", "english_plus_given", 7 if eng else 0),
            (f"{''.join(pin).title()} {pin_fam}", "mandarin_pinyin", 7),
            (f"{pin_fam} {''.join(pin).title()}", "mandarin_pinyin_family_first", 3),
        ]
    elif o == "tw":
        a, b = p.given.split("-")
        pin = [s.title() for s in _cn_parts(p)]
        pin_fam = "".join(surname_pinyin(p.fam_hanzi)).title()
        options = [
            (f"{a}-{b[0].upper() + b[1:]} {fam}", "hyphenated", 35),
            (f"{fam} {a}-{b}", "family_given", 10),
            (f"{a} {b[0].upper() + b[1:]} {fam}", "spaced_syllables", 8),
            (f"{a}{b} {fam}", "joined", 10),
            (f"{a[0]}.-{b[0].upper()}. {fam}", "initials_hyphen", 7),
            (f"{''.join(pin).title()} {pin_fam}", "mandarin_pinyin", 15),
            (f"{fam}, {a}-{b[0].upper() + b[1:]}", "comma", 7),
            (f"{p.english} {fam}" if p.english else f"{a}-{b} {fam}", "english_name", 6),
        ]
    elif o == "vn":
        vf, vm, vg = p.extra["vn"]
        from .romanize import strip_accents as sa
        f0, m0, g0 = sa(vf), sa(vm), sa(vg)
        if family:
            f0 = family
        options = [
            (f"{g0} {m0} {f0}", "given_middle_family", 20),
            (f"{m0} {g0} {f0}", "middle_given_family", 15),
            (f"{f0} {m0} {g0}", "family_middle_given", 20),
            (f"{vf} {vm} {vg}", "native_with_diacritics", 10),
            (f"{g0} {f0}", "given_family_no_middle", 15),
            (f"{g0[0]}. {m0[0]}. {f0}", "initials", 5),
            (f"{f0}, {m0[0]}. {g0[0]}.", "comma_initials", 5),
            (f"{f0}, {g0} {m0}", "comma_given_middle", 5),
        ]
    elif o == "kr":
        parts = p.extra["kr"]
        variant = rng.choice(KR_FAMILY[fam]) if fam in KR_FAMILY else fam
        hy = "-".join([parts[0].title(), parts[1].title()])
        options = [
            (f"{hy} {fam}", "hyphenated", 30),
            (f"{''.join(parts).title()} {fam}", "joined", 20),
            (f"{fam} {parts[0].title()}-{parts[1]}", "family_given", 10),
            (f"{parts[0][0].upper()}.-{parts[1][0].upper()}. {fam}", "initials_hyphen", 8),
            (f"{parts[0].title()} {parts[1].title()} {fam}", "spaced", 8),
            (f"{hy} {variant}", "surname_variant", 14),
            (f"{fam}, {hy}", "comma", 10),
        ]
    else:
        first, middle = p.extra["first"], p.extra["middle"]
        nick = NICKNAMES.get(first)
        from .romanize import strip_accents as sa
        options = [
            (f"{first} {fam}", "first_family", 35),
            (f"{first} {middle}. {fam}" if middle else f"{first} {fam}", "first_middle_family", 15),
            (f"{first[0]}. {fam}", "initial", 12),
            (f"{first[0]}. {middle}. {fam}" if middle else f"{first[0]}. {fam}", "initials", 10),
            (f"{fam}, {first}", "comma", 8),
            (f"{fam}, {first[0]}. {middle + '.' if middle else ''}".strip(), "comma_initials", 5),
            (f"{nick} {fam}" if nick else f"{first} {fam}", "nickname", 8 if nick else 0),
            (f"{first} {sa(fam)}", "accents_stripped", 7),
        ]
    names, labels, weights = zip(*options)
    i = rng.choices(range(len(names)), weights)[0]
    out, label = names[i], labels[i]
    if rng.random() < 0.015:
        out, label = _typo(rng, out), label + "+typo"
    return out, label


# --------------------------------------------------------------------------- #
# Building the two sources
# --------------------------------------------------------------------------- #

DEPTS = ["CSC", "MTH", "PHY", "CHM", "BIO", "ECO", "EDU", "MED", "ENG", "LAN"]
DEPT_PRINT = {
    "CSC": ["School of Computing", "Dept. of Computer Science", "Computer Science"],
    "MTH": ["School of Mathematics", "Dept. of Mathematics", "Mathematics"],
    "PHY": ["Department of Physics", "Dept. of Physics", "Physics"],
    "CHM": ["Department of Chemistry", "Chemistry"],
    "BIO": ["School of Life Sciences", "Biology"],
    "ECO": ["Department of Economics", "Economics"],
    "EDU": ["Faculty of Education", "Education"],
    "MED": ["School of Medicine", "Faculty of Medicine"],
    "ENG": ["Department of Civil Engineering", "Civil Engineering"],
    "LAN": ["School of Languages", "Linguistics"],
    "CMS": ["School of Computing and Mathematical Sciences", "Computing and Mathematical Sciences"],
}
INST_PRINT = ["Harbourview University", "Harbourview Univ", "Univ of Harbourview", "HVU", "University of Harbourview"]


@dataclass
class Staff:
    staff_id: str
    person: Person
    dept: str
    start: date
    end: date | None
    staff_type: str
    dob: date
    hr_orcid: str
    email: str
    hr_given_override: str = ""   # HR data-entry error, corrected in run 2


def rand_date(rng: random.Random, a: date, b: date) -> date:
    return a + timedelta(days=rng.randint(0, max(0, (b - a).days)))


def build(out_dir: Path = ROOT / "data", truth_dir: Path = ROOT / "truth") -> None:
    rng = random.Random(SEED)
    nf = NameFactory(rng)
    staff: list[Staff] = []
    sid = 0

    def new_staff(person: Person, dept: str, start: date, end: date | None, stype: str, dob: date) -> Staff:
        nonlocal sid
        sid += 1
        local = person.given.split()[0].split("-")[0].lower() if person.origin != "vn" else person.given.split()[-1].lower()
        from .romanize import norm_token
        email = f"{norm_token(local)}.{norm_token(person.family)}{sid % 97}@hvu.example"
        hr_orcid = person.orcid if (person.orcid and rng.random() < 0.6) else ""
        return Staff(f"S{sid:05d}", person, dept, start, end, stype, dob, hr_orcid, email)

    # 1) staff register at run 1
    for _ in range(1200):
        p = nf.make()
        stype = "academic" if rng.random() < 0.78 else "professional"
        dept = rng.choice(DEPTS) if stype == "academic" else rng.choice(DEPTS + ["ADM"] * 4)
        if stype == "academic" and rng.random() < 0.85:
            p.orcid = make_orcid(rng)
        start = rand_date(rng, date(2005, 1, 1), date(2026, 6, 30))
        end = rand_date(rng, start + timedelta(days=200), RUN1_DATE) if rng.random() < 0.12 else None
        dob = rand_date(rng, date(1958, 1, 1), date(1996, 12, 31))
        staff.append(new_staff(p, dept, start, end, stype, dob))

    # 2) rehires: the same person gets a second staff ID (a classic HR duplicate)
    for s in rng.sample([s for s in staff if s.staff_type == "academic" and s.end is None
                         and s.start < date(2020, 1, 1)], 12):
        old_end = rand_date(rng, date(2020, 6, 1), date(2022, 12, 31))
        new_start = old_end + timedelta(days=rng.randint(90, 400))
        s.end = old_end
        twin = new_staff(s.person, s.dept, new_start, None, "academic", s.dob)
        twin.hr_orcid = ""                       # ORCID not carried over to the new record
        staff.append(twin)

    # 3) HR data-entry errors in given names (fixed in run 2)
    fixable = [s for s in staff if s.staff_type == "academic" and s.person.origin in ("cn", "tw", "west")
               and len(s.person.given) >= 6 and s.end is None]
    for s in rng.sample(fixable, 6):
        g = list(s.person.given)
        j = rng.randrange(1, len(g) - 2)
        g[j], g[j + 1] = g[j + 1], g[j]
        s.hr_given_override = "".join(g)

    # 4) researchers who are not on the HR register
    externals = [nf.make() for _ in range(700)]
    for e in externals:
        if rng.random() < 0.5:
            e.orcid = make_orcid(rng)
    # name twins: different people who share a staff member's printed name
    twin_src = rng.sample([s for s in staff if s.person.origin in ("cn", "hk", "kr", "vn")], 90)
    name_twins = []
    for s in twin_src:
        t = replace(s.person, person_id=nf.new_id(), orcid=make_orcid(rng) if rng.random() < 0.5 else "")
        name_twins.append(t)
    students = [nf.make(rng.choice(["cn", "cn", "hk", "vn", "west"])) for _ in range(50)]
    # a few students share a name with a staff member in the same department (cannot be separated without ORCID)
    student_dept = {st.person_id: rng.choice(DEPTS) for st in students}
    for s in rng.sample([s for s in staff if s.staff_type == "academic" and s.person.origin == "cn"], 8):
        st = replace(s.person, person_id=nf.new_id(), orcid="")
        students.append(st)
        student_dept[st.person_id] = s.dept

    academics = [s for s in staff if s.staff_type == "academic"]
    productivity = {s.staff_id: rng.choice([0, 0.5, 1, 1, 2, 3, 5]) for s in academics}

    # 5) a few research-system records carry another staff member's ORCID (bad merge upstream)
    wrong_orcid_targets = set(rng.sample([s.staff_id for s in academics if s.person.orcid], 5))

    records: list[dict] = []
    truth: list[dict] = []
    rid = 0
    oid = 0

    def active_record(person: Person, when: date) -> Staff | None:
        cands = [s for s in staff if s.person.person_id == person.person_id
                 and s.start - timedelta(days=60) <= when and (s.end is None or when <= s.end + timedelta(days=180))]
        return cands[-1] if cands else None

    def add_record(person: Person, output_id: str, pos: int, when: date, affiliation: str,
                   staff_id: str | None, kind: str, run: int, family: str | None = None) -> None:
        nonlocal rid
        rid += 1
        name, style = print_name(person, rng, family)
        orcid = person.orcid if (person.orcid and rng.random() < 0.5) else ""
        if orcid and rng.random() < 0.006:          # transposed digits: fails the ISO 7064 check digit
            d = list(orcid.replace("-", ""))
            k = rng.randrange(8, 14)
            if d[k] != d[k + 1]:
                d[k], d[k + 1] = d[k + 1], d[k]
                orcid = "-".join("".join(d)[i:i + 4] for i in range(0, 16, 4))
                style += "+orcid_typo"
        if staff_id in wrong_orcid_targets and rng.random() < 0.5:
            donor = rng.choice([s for s in academics if s.person.orcid and s.staff_id != staff_id])
            orcid = donor.person.orcid
            style += "+wrong_orcid"
        email = ""
        if pos == 1 and staff_id and rng.random() < 0.25:
            email = next(s.email for s in staff if s.staff_id == staff_id)
        records.append({"record_id": f"R{rid:06d}", "output_id": output_id, "author_position": pos,
                        "author_name": name, "affiliation": affiliation, "orcid": orcid, "email": email,
                        "pub_date": when.isoformat(), "first_seen_run": run})
        truth.append({"record_id": f"R{rid:06d}", "person_id": person.person_id, "staff_id": staff_id or "",
                      "origin": person.origin, "kind": kind, "print_style": style})

    def hvu_affiliation(dept: str, when: date, run: int) -> str:
        r = rng.random()
        inst = rng.choice(INST_PRINT)
        if r < 0.04:
            return ""
        if r < 0.10:
            return f"{inst}, Harbourview"
        if dept in ("CSC", "MTH") and run == 2 and rng.random() < 0.5:
            dept = "CMS"
        if dept == "ADM":
            return f"{inst}, Harbourview"
        return f"{rng.choice(DEPT_PRINT[dept])}, {inst}, Harbourview"

    def other_affiliation() -> str:
        return "" if rng.random() < 0.08 else f"{rng.choice(OTHER_INSTITUTIONS)}"

    def make_outputs(n: int, lo: date, hi: date, run: int) -> None:
        nonlocal oid
        weights = [productivity[s.staff_id] for s in academics]
        for _ in range(n):
            lead = rng.choices(academics, weights)[0]
            lo_s = max(lo, lead.start - timedelta(days=30))
            hi_s = min(hi, lead.end + timedelta(days=150)) if lead.end else hi
            if lo_s > hi_s:
                continue
            when = rand_date(rng, lo_s, hi_s)
            st = active_record(lead.person, when) or lead
            oid += 1
            out_id = f"O{oid:05d}"
            authors: list[tuple[str, object]] = [("staff", st)]
            peers = [s for s in academics if s.dept == lead.dept and s.person.person_id != lead.person.person_id
                     and s.start <= when and (s.end is None or when <= s.end)]
            for peer in rng.sample(peers, min(len(peers), rng.choice([0, 0, 1, 1, 2]))):
                authors.append(("staff", peer))
            for _ in range(rng.choice([0, 1, 1, 2, 3, 4])):
                pool = rng.random()
                if pool < 0.12:
                    authors.append(("twin", rng.choice(name_twins)))
                elif pool < 0.20:
                    authors.append(("student", rng.choice(students)))
                else:
                    authors.append(("external", rng.choice(externals)))
            rng.shuffle(authors)
            for pos, (kind, who) in enumerate(authors, start=1):
                if kind == "staff":
                    change = who.person.extra.get("name_change_date")
                    family = who.person.former_family if (change and when < change) else None
                    add_record(who.person, out_id, pos, when, hvu_affiliation(who.dept, when, run),
                               who.staff_id, "staff", run, family)
                elif kind == "student":
                    add_record(who, out_id, pos, when, hvu_affiliation(student_dept[who.person_id], when, run),
                               None, "student", run)
                else:
                    add_record(who, out_id, pos, when, other_affiliation(), None, kind, run)

    # one married-name change: papers before mid-2024 carry the birth name, later ones the married name;
    # HR only records the change (keeping the birth name as former_family_name) in run 2
    bride = rng.choice([s for s in academics if s.person.origin == "west" and s.person.sex == "F" and s.end is None
                        and productivity[s.staff_id] >= 2 and s.start < date(2022, 1, 1)])
    bride.person.former_family = bride.person.family
    bride.person.family = rng.choice([f for f in WEST_FAMILY if f != bride.person.family])
    bride.person.extra["name_change_date"] = date(2024, 6, 1)

    make_outputs(1500, PUB_START, RUN1_DATE, run=1)
    run1_record_count = len(records)

    # ---- decide run-2 HR changes -------------------------------------- #
    stale_codes = set(rng.sample([s.staff_id for s in staff if s.dept in ("CSC", "MTH") and s.end is None], 6))
    leavers = set(rng.sample([s.staff_id for s in academics if s.end is None and s is not bride], 15))
    new_hires: list[Staff] = []
    for _ in range(25):
        p = nf.make()
        p.orcid = make_orcid(rng) if rng.random() < 0.8 else ""
        st = new_staff(p, rng.choice(DEPTS), rand_date(rng, date(2026, 11, 1), date(2026, 11, 20)), None,
                       "academic", rand_date(rng, date(1975, 1, 1), date(1996, 12, 31)))
        new_hires.append(st)
        staff.append(st)
        productivity[st.staff_id] = 3
    new_hire_ids = {s.staff_id for s in new_hires}

    def hr_rows(run: int) -> list[dict]:
        rows = []
        for s in staff:
            if run == 1 and s.staff_id in new_hire_ids:
                continue
            p = s.person
            dept = s.dept
            if run == 2 and dept in ("CSC", "MTH") and s.staff_id not in stale_codes:
                dept = "CMS"
            given = s.hr_given_override if (run == 1 and s.hr_given_override) else p.given
            family, former = p.family, ""
            if p.former_family:
                family, former = (p.former_family, "") if run == 1 else (p.family, p.former_family)
            end = s.end
            if run == 2 and s.staff_id in leavers:
                end = date(2026, 11, 15)
            rows.append({"staff_id": s.staff_id, "family_name": family, "given_name": given,
                         "name_native": p.native, "preferred_english_name": p.english,
                         "former_family_name": former, "date_of_birth": s.dob.isoformat(),
                         "department_code": dept, "staff_type": s.staff_type,
                         "start_date": s.start.isoformat(), "end_date": end.isoformat() if end else "",
                         "orcid": s.hr_orcid, "email": s.email})
        return rows

    hr1 = hr_rows(1)
    run1_records = [dict(r) for r in records]

    # ---- run 2: new publications and corrections ------------------------- #
    academics.extend(new_hires)
    make_outputs(190, date(2026, 11, 1), RUN2_DATE, run=2)
    # source corrections: the research office adds ORCIDs to some old records
    corrected = 0
    tmap = {t["record_id"]: t for t in truth}
    by_staff = {s.staff_id: s for s in staff}
    for r in records[:run1_record_count]:
        t = tmap[r["record_id"]]
        if t["kind"] == "staff" and not r["orcid"] and corrected < 20 and rng.random() < 0.02:
            person = by_staff[t["staff_id"]].person
            if person.orcid:
                r["orcid"] = person.orcid
                corrected += 1
    hr2 = hr_rows(2)

    # ---- write ----------------------------------------------------------- #
    out_dir.mkdir(parents=True, exist_ok=True)
    truth_dir.mkdir(parents=True, exist_ok=True)
    rec_cols = ["record_id", "output_id", "author_position", "author_name", "affiliation", "orcid", "email", "pub_date"]
    _write(out_dir / "run1" / "hr_staff.csv", hr1)
    _write(out_dir / "run1" / "research_outputs.csv", [{k: r[k] for k in rec_cols} for r in run1_records])
    _write(out_dir / "run2" / "hr_staff.csv", hr2)
    _write(out_dir / "run2" / "research_outputs.csv", [{k: r[k] for k in rec_cols} for r in records])
    _write(truth_dir / "record_truth.csv", truth)
    dup_pairs = {}
    for s in staff:
        dup_pairs.setdefault(s.person.person_id, []).append(s.staff_id)
    _write(truth_dir / "staff_truth.csv", [{"staff_id": s.staff_id, "person_id": s.person.person_id,
                                            "origin": s.person.origin} for s in staff])
    _write(truth_dir / "planted_changes.csv",
           [{"change": "hr_given_typo_fixed_run2", "staff_id": s.staff_id} for s in staff if s.hr_given_override]
           + [{"change": "stale_department_code_run2", "staff_id": x} for x in sorted(stale_codes)]
           + [{"change": "leaver_run2", "staff_id": x} for x in sorted(leavers)]
           + [{"change": "married_name_run2", "staff_id": bride.staff_id}]
           + [{"change": "new_hire_run2", "staff_id": s.staff_id} for s in new_hires]
           + [{"change": "rehire_duplicate", "staff_id": "|".join(v)} for v in dup_pairs.values() if len(v) > 1]
           + [{"change": "wrong_orcid_upstream", "staff_id": x} for x in sorted(wrong_orcid_targets)])
    print(f"run1: {len(hr1)} staff, {len(run1_records)} author records")
    print(f"run2: {len(hr2)} staff, {len(records)} author records ({corrected} old records corrected)")


def _write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols: list[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    build()
