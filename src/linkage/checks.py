"""Checks run before matching: completeness against the previous run, and reference-data drift."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
IDENTITY_COLS = ["family_name", "given_name", "name_native", "preferred_english_name", "former_family_name",
                 "date_of_birth"]


def completeness(prev_dir: Path | None, cur_dir: Path) -> pd.DataFrame:
    """Row counts and row-level changes for both sources against the previous run."""
    rows = []
    for name, key in (("hr_staff.csv", "staff_id"), ("research_outputs.csv", "record_id")):
        cur = pd.read_csv(cur_dir / name, dtype=str).fillna("")
        row = {"source": name, "rows_now": len(cur), "duplicate_keys": int(cur[key].duplicated().sum())}
        if prev_dir is not None:
            prev = pd.read_csv(prev_dir / name, dtype=str).fillna("")
            merged = prev.merge(cur, on=key, how="outer", suffixes=("_prev", ""), indicator="side")
            both = merged[merged.side == "both"]
            cols = [c for c in prev.columns if c != key and c in cur.columns]
            changed = both[[any(r[f"{c}_prev"] != r[c] for c in cols) for _, r in both.iterrows()]]
            row.update(rows_prev=len(prev), added=int((merged.side == "right_only").sum()),
                       removed=int((merged.side == "left_only").sum()), changed=len(changed))
        rows.append(row)
    return pd.DataFrame(rows)


def changed_rows(prev_dir: Path, cur_dir: Path, name: str, key: str) -> pd.DataFrame:
    """Long table of every changed field: key, field, old, new."""
    prev = pd.read_csv(prev_dir / name, dtype=str).fillna("").set_index(key)
    cur = pd.read_csv(cur_dir / name, dtype=str).fillna("").set_index(key)
    common = prev.index.intersection(cur.index)
    out = []
    for col in prev.columns.intersection(cur.columns):
        a, b = prev.loc[common, col], cur.loc[common, col]
        for k in common[(a != b).values]:
            out.append({key: k, "field": col, "old": a[k], "new": b[k]})
    return pd.DataFrame(out, columns=[key, "field", "old", "new"])


def reference_drift(ref_version: int, cur_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(changes to the department reference since the previous version, HR rows still on retired codes)."""
    cur = pd.read_csv(ROOT / "reference" / f"departments_v{ref_version}.csv", dtype=str).fillna("")
    hr = pd.read_csv(cur_dir / "hr_staff.csv", dtype=str).fillna("")
    changes = pd.DataFrame(columns=["code", "change", "detail"])
    if ref_version > 1:
        prev = pd.read_csv(ROOT / "reference" / f"departments_v{ref_version - 1}.csv", dtype=str).fillna("")
        m = prev.merge(cur, on="code", how="outer", suffixes=("_prev", ""), indicator="side")
        rows = []
        for r in m.itertuples():
            if r.side == "right_only":
                rows.append({"code": r.code, "change": "added", "detail": r.name})
            elif r.side == "left_only":
                rows.append({"code": r.code, "change": "removed", "detail": r.name_prev})
            elif r.status != r.status_prev:
                rows.append({"code": r.code, "change": f"{r.status_prev} -> {r.status}",
                             "detail": f"successor {r.successor}" if r.successor else ""})
        changes = pd.DataFrame(rows, columns=["code", "change", "detail"])
    retired = set(cur.loc[cur.status == "retired", "code"])
    unknown = set(hr.department_code) - set(cur.code)
    stale = hr[hr.department_code.isin(retired | unknown) & (hr.end_date == "")]
    stale = stale[["staff_id", "department_code"]].assign(
        problem=stale.department_code.map(lambda c: "retired code" if c in retired else "code not in reference"))
    return changes, stale
