"""Score candidate pairs and sort every author record into auto-link, exception or no-link."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from .keys import build_key_table
from .romanize import split_printed_name

ROOT = Path(__file__).resolve().parents[2]

# Evidence weights, roughly log2 odds. Set by hand before looking at results, then left alone.
W_GIVEN = {"exact": 6.0, "fuzzy": 4.0, "initials": 3.0, "initial_single": 1.5, "initial_first": 1.5,
           "none": 0.0, "mismatch": -4.0, "no_name_match": -6.0}
W_FAMILY = {"official": 2.0, "former": 2.0, "pinyin": 1.5, "wade_giles": 1.5, "hong_kong": 1.5,
            "taiwan": 1.5, "native": 1.5, "surname_group": 1.0, "fuzzy": 0.0}
W_INST_HVU, W_INST_OTHER = 3.0, -6.0
W_DEPT_MATCH, W_DEPT_MISMATCH = 2.0, -1.5
W_IN_PERIOD, W_OUT_PERIOD = 1.0, -3.0
W_ORCID_MATCH, W_ORCID_CONFLICT, W_EMAIL = 12.0, -12.0, 10.0
AUTO, REVIEW, MARGIN = 10.0, 6.0, 3.0


@dataclass
class Reference:
    inst_aliases: dict[str, str]
    dept_alias: dict[str, str]        # alias -> code
    dept_canonical: dict[str, str]    # code -> code after following successors


def load_reference(version: int) -> Reference:
    inst = pd.read_csv(ROOT / "reference" / "institution_aliases.csv")
    depts = pd.read_csv(ROOT / "reference" / f"departments_v{version}.csv", dtype=str).fillna("")
    alias = {}
    for r in depts.itertuples():
        for a in r.aliases.split("|"):
            alias[a.strip().lower()] = r.code
    canon = {}
    for r in depts.itertuples():
        c = r.code
        seen = set()
        while c and c not in seen:
            seen.add(c)
            nxt = depts.loc[depts.code == c, "successor"]
            if nxt.empty or not nxt.iloc[0]:
                break
            c = nxt.iloc[0]
        canon[r.code] = c
    return Reference(dict(zip(inst.alias.str.lower(), inst.institution)), alias, canon)


def orcid_valid(orcid: str) -> bool:
    d = orcid.replace("-", "")
    if len(d) != 16 or not d[:15].isdigit():
        return False
    total = 0
    for ch in d[:15]:
        total = (total + int(ch)) * 2
    check = (12 - total % 11) % 11
    return d[15] == ("X" if check == 10 else str(check))


def parse_affiliation(aff: str, ref: Reference) -> tuple[str, str]:
    """Return (institution: HVU / other / missing, department code or '')."""
    a = (aff or "").lower()
    if not a.strip():
        return "missing", ""
    inst = "HVU" if any(k in a for k in ref.inst_aliases) else "other"
    dept = ""
    for alias in sorted(ref.dept_alias, key=len, reverse=True):   # longest alias wins
        if alias in a:
            dept = ref.dept_alias[alias]
            break
    return inst, dept


def explode_names(b: pd.DataFrame) -> pd.DataFrame:
    """One row per way of reading a printed name: which token(s) are the family name."""
    rows = []
    for rec in b.itertuples():
        fam, tokens, flags = split_printed_name(rec.author_name)
        readings = []
        if fam:
            n = len(fam.split())
            readings.append((fam.replace(" ", ""), list(zip(tokens[n:], flags[n:]))))
        else:
            for i, (t, f) in enumerate(zip(tokens, flags)):
                if f == "F":
                    readings.append((t, list(zip(tokens[:i] + tokens[i + 1:], flags[:i] + flags[i + 1:]))))
                if i + 1 < len(tokens) and f == "F" and flags[i + 1] == "F":   # two-word surnames: Au Yeung
                    readings.append((t + tokens[i + 1], list(zip(tokens[:i] + tokens[i + 2:], flags[:i] + flags[i + 2:]))))
        for k, (fam_key, rest) in enumerate(readings):
            rows.append({"record_id": rec.record_id, "cand_id": k, "fam_key": fam_key,
                         "given_join": "".join(t for t, _ in rest),
                         "given_initials": "".join(t[0] for t, _ in rest),
                         "n_initials": sum(1 for _, f in rest if f == "I"),
                         "full_tokens": [t for t, f in rest if f == "F"]})
    return pd.DataFrame(rows)


def hr_duplicate_groups(hr: pd.DataFrame) -> dict[str, str]:
    """Staff records that look like one person: same name (native if present) and same date of birth."""
    key = hr["name_native"].where(hr["name_native"] != "", hr["family_name"] + "|" + hr["given_name"])
    grp = (key + "|" + hr["date_of_birth"]).rename("g")
    counts = grp.map(grp.value_counts())
    return {s: g for s, g, c in zip(hr.staff_id, grp, counts) if c > 1}


def score(run_dir: Path, ref_version: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    hr = pd.read_csv(run_dir / "hr_staff.csv", dtype=str).fillna("")
    b = pd.read_csv(run_dir / "research_outputs.csv", dtype=str).fillna("")
    ref = load_reference(ref_version)
    hr_fam, hr_giv = build_key_table(hr)
    b_fam = explode_names(b)
    con = duckdb.connect()
    con.register("b_fam", b_fam)
    con.register("hr_fam", hr_fam)
    con.register("hr_giv", hr_giv)
    con.register("b_ids", b[["record_id", "orcid", "email"]])
    con.register("hr_ids", hr[["staff_id", "orcid", "email"]])
    pairs = con.execute((ROOT / "sql" / "candidates.sql").read_text()).df()

    aff = b.set_index("record_id")["affiliation"].map(lambda a: parse_affiliation(a, ref))
    b_info = pd.DataFrame({"inst": aff.str[0], "aff_dept": aff.str[1]})
    b_info = b_info.join(b.set_index("record_id")[["orcid", "email", "pub_date", "output_id", "author_name"]])
    hr_i = hr.set_index("staff_id")
    p = pairs.join(b_info, on="record_id").join(
        hr_i[["orcid", "email", "department_code", "start_date", "end_date"]].add_prefix("hr_"), on="staff_id")

    p["w_given"] = p.given_match.map(W_GIVEN)
    p["w_family"] = p.family_source.map(W_FAMILY).fillna(0.0)
    p["w_inst"] = p.inst.map({"HVU": W_INST_HVU, "other": W_INST_OTHER, "missing": 0.0})
    canon = ref.dept_canonical
    same_dept = p.aff_dept.map(lambda d: canon.get(d, d)) == p.hr_department_code.map(lambda d: canon.get(d, d))
    p["w_dept"] = 0.0
    known = (p.aff_dept != "") & (p.hr_department_code != "")
    p.loc[known & same_dept, "w_dept"] = W_DEPT_MATCH
    p.loc[known & ~same_dept, "w_dept"] = W_DEPT_MISMATCH
    pub = pd.to_datetime(p.pub_date)
    start = pd.to_datetime(p.hr_start_date) - timedelta(days=180)
    end = pd.to_datetime(p.hr_end_date.replace("", "2100-01-01")) + timedelta(days=365)
    p["in_period"] = (pub >= start) & (pub <= end)
    p["w_period"] = p.in_period.map({True: W_IN_PERIOD, False: W_OUT_PERIOD})
    p["orcid_valid"] = p.orcid.map(lambda o: orcid_valid(o) if o else False)
    p["orcid_invalid"] = (p.orcid != "") & ~p.orcid_valid
    p["w_orcid"] = 0.0
    both = p.orcid_valid & (p.hr_orcid != "")
    p.loc[both & (p.orcid == p.hr_orcid), "w_orcid"] = W_ORCID_MATCH
    p.loc[both & (p.orcid != p.hr_orcid), "w_orcid"] = W_ORCID_CONFLICT
    p["w_email"] = ((p.email != "") & (p.email.str.lower() == p.hr_email.str.lower())).map({True: W_EMAIL, False: 0.0})
    p["name_score"] = p.w_given + p.w_family + p.w_inst + p.w_dept + p.w_period
    p["score"] = p.name_score + p.w_orcid + p.w_email
    return p, hr, b


def classify(p: pd.DataFrame, hr: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """One row per author record: outcome = auto_link / exception / no_link."""
    dup = hr_duplicate_groups(hr)
    out = []
    grouped = {k: g.sort_values("score", ascending=False) for k, g in p.groupby("record_id")}
    for rid in b.record_id:
        g = grouped.get(rid)
        base = {"record_id": rid, "staff_id": "", "score": None, "second_staff_id": "", "second_score": None,
                "outcome": "no_link", "exception": "", "candidates": ""}
        if g is None or g.empty:
            out.append(base)
            continue
        top, second = g.iloc[0], (g.iloc[1] if len(g) > 1 else None)
        base.update(staff_id=top.staff_id, score=round(top.score, 2),
                    candidates="; ".join(f"{r.staff_id}:{r.score:.1f}" for r in g.head(4).itertuples()))
        if second is not None:
            base.update(second_staff_id=second.staff_id, second_score=round(second.score, 2))
        # Identifier conflicts: an ORCID or e-mail on the record points one way, the printed name another.
        grp = dup.get(top.staff_id)
        sibling = g.staff_id.map(lambda x: grp is not None and dup.get(x) == grp)   # same person, other staff ID
        id_hit = (g.w_orcid > 0) | (g.w_email > 0)
        top_id_vs_name = bool(id_hit.iloc[0]) and top.given_match in ("mismatch", "no_name_match")
        id_elsewhere = bool((id_hit & ~sibling).iloc[1:].any())
        by_name = g.sort_values("name_score", ascending=False)
        bn = by_name.iloc[0]
        bn_unique = len(by_name) == 1 or by_name.iloc[1].name_score <= bn.name_score - MARGIN
        name_vs_hr_orcid = bn.w_orcid < 0 and bn.name_score >= AUTO and bn_unique
        margin_ok = second is None or (top.score - second.score) >= MARGIN
        same_person = bool(sibling.iloc[1:].any())
        if top_id_vs_name or id_elsewhere or name_vs_hr_orcid:
            base.update(outcome="exception", exception="IDENTIFIER_CONFLICT")
        elif top.score >= AUTO and same_person:
            base.update(outcome="exception", exception="HR_DUPLICATE")
        elif top.score >= AUTO and margin_ok and not top.orcid_invalid:
            base.update(outcome="auto_link")
        elif top.score >= REVIEW or (top.orcid_invalid and top.name_score >= REVIEW):
            if top.orcid_invalid:
                exc = "INVALID_ORCID"
            elif not margin_ok:
                exc = "AMBIGUOUS"
            else:
                exc = "LOW_CONFIDENCE"
            base.update(outcome="exception", exception=exc)
        else:
            base.update(staff_id="")
        out.append(base)
    return pd.DataFrame(out)
