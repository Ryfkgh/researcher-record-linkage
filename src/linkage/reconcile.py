"""Reconcile this run's links with the previous run and explain every movement.

A movement is any record whose outcome changed: newly linked, unlinked, re-pointed to a
different staff ID, or moved into / out of the open queue. Each one gets a cause found by
diffing the inputs, so "links went up by 312" becomes a list of reasons that add up.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .checks import changed_rows


def outcome_table(links: pd.DataFrame, decisions: pd.DataFrame, b: pd.DataFrame) -> pd.Series:
    """record_id -> staff_id, 'OPEN' or '' (no link)."""
    s = pd.Series("", index=b.record_id, name="outcome")
    if len(decisions):
        s[decisions.loc[decisions.decision == "open", "record_id"]] = "OPEN"
    s[links.record_id] = links.staff_id.values
    return s


def reconcile(prev: pd.Series, cur: pd.Series, prev_dir: Path, cur_dir: Path, b: pd.DataFrame,
              pairs: pd.DataFrame, ref_changed_codes: set[str], run: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (movements with causes, audit log of changed values)."""
    hr_changes = changed_rows(prev_dir, cur_dir, "hr_staff.csv", "staff_id")
    b_changes = changed_rows(prev_dir, cur_dir, "research_outputs.csv", "record_id")
    hr_prev = pd.read_csv(prev_dir / "hr_staff.csv", dtype=str).fillna("")
    hr_cur = pd.read_csv(cur_dir / "hr_staff.csv", dtype=str).fillna("")
    new_staff = set(hr_cur.staff_id) - set(hr_prev.staff_id)
    cand = pairs.groupby("record_id")["staff_id"].apply(set).to_dict()
    hr_field = hr_changes.groupby("staff_id")["field"].apply(set).to_dict()
    b_field = b_changes.groupby("record_id")["field"].apply(set).to_dict()
    dept_prev = hr_prev.set_index("staff_id")["department_code"].to_dict()
    output_of = b.set_index("record_id")["output_id"]
    moved = [r for r, v in cur.items() if r in prev.index and prev[r] != v]
    moved_outputs = output_of[moved].value_counts().to_dict()

    rows = []
    for rid, now in cur.items():
        before = prev.get(rid)
        if before is None:
            kind = "new_record"
            cause = "New publication in this export"
        elif before == now:
            continue
        else:
            kind = (("linked" if before in ("", "OPEN") else "relinked") if now not in ("", "OPEN")
                    else ("opened" if now == "OPEN" else "unlinked"))
            involved = cand.get(rid, set()) | ({before} - {"", "OPEN"}) | ({now} - {"", "OPEN"})
            reasons = []
            if rid in b_field:
                reasons.append("research export corrected (" + ", ".join(sorted(b_field[rid])) + ")")
            for s in sorted(involved):
                if s in new_staff:
                    reasons.append(f"new HR record {s}")
                f = hr_field.get(s, set())
                if f & {"given_name", "family_name", "former_family_name", "name_native"}:
                    reasons.append(f"HR name fields changed for {s} (" + ", ".join(sorted(f & set(
                        ["given_name", "family_name", "former_family_name", "name_native"]))) + ")")
                if "end_date" in f:
                    reasons.append(f"HR end date changed for {s}")
                if "department_code" in f or dept_prev.get(s) in ref_changed_codes:
                    reasons.append(f"department reference/code changed for {s}")
            if not reasons and moved_outputs.get(output_of[rid], 0) > 1:
                reasons.append("co-author evidence changed (another author on the same output moved)")
            if not reasons:
                reasons.append("UNEXPLAINED - investigate")
            cause = "; ".join(dict.fromkeys(reasons))
        rows.append({"run": run, "record_id": rid, "movement": kind, "before": before or "", "after": now,
                     "cause": cause})
    mv = pd.DataFrame(rows, columns=["run", "record_id", "movement", "before", "after", "cause"])
    audit = mv[mv.movement != "new_record"].rename(columns={"before": "old_value", "after": "new_value"})
    audit = audit.assign(field="staff_link")[["run", "record_id", "field", "old_value", "new_value", "cause"]]
    return mv, audit
