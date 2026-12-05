"""Run one monthly cycle: checks -> candidates -> scoring -> exception review -> reconciliation -> report."""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from .checks import changed_rows, completeness, reference_drift
from .match import classify, load_reference, score
from .reconcile import outcome_table, reconcile
from .review import resolve

ROOT = Path(__file__).resolve().parents[2]
REF_VERSION = {1: 1, 2: 2}


def run(n: int) -> dict:
    data = ROOT / "data" / f"run{n}"
    prev_data = ROOT / "data" / f"run{n - 1}" if n > 1 else None
    out = ROOT / "output" / f"run{n}"
    out.mkdir(parents=True, exist_ok=True)

    comp = completeness(prev_data, data)
    ref_changes, stale = reference_drift(REF_VERSION[n], data)
    pairs, hr, b = score(data, REF_VERSION[n])
    cls = classify(pairs, hr, b)
    links, decisions, issues = resolve(cls, pairs, hr, b, n)
    for r in stale.itertuples():
        issues = pd.concat([issues, pd.DataFrame([{
            "run": n, "issue": "stale_department_code", "owner": "HR", "ref": r.staff_id,
            "detail": f"Active staff still on {r.department_code} ({r.problem})"}])], ignore_index=True)

    issues = issues.drop_duplicates(subset=["issue", "ref"]).reset_index(drop=True)   # one row per problem, not per record
    outcomes = outcome_table(links, decisions, b)
    outcomes.rename("outcome").to_frame().to_csv(out / "outcomes.csv")
    links.sort_values("record_id").to_csv(out / "links.csv", index=False)
    cls[cls.outcome == "exception"].to_csv(out / "exceptions.csv", index=False)
    decisions.to_csv(out / "decisions.csv", index=False)
    issues.to_csv(out / "source_issues.csv", index=False)
    comp.to_csv(out / "completeness.csv", index=False)
    ref_changes.to_csv(out / "reference_changes.csv", index=False)

    movements = audit = None
    if n > 1:
        prev = pd.read_csv(ROOT / "output" / f"run{n - 1}" / "outcomes.csv", dtype=str,
                           index_col=0).fillna("")["outcome"]
        changed_codes = set(ref_changes.code)
        movements, audit = reconcile(prev, outcomes, prev_data, data, b, pairs, changed_codes, n)
        movements.to_csv(out / "movements.csv", index=False)
        audit.to_csv(out / "audit_log.csv", index=False)

    from .report import quality_report
    hr_fields = changed_rows(prev_data, data, "hr_staff.csv", "staff_id") if prev_data else None
    quality_report(n, out, hr, b, cls, links, decisions, issues, comp, ref_changes, stale, movements, hr_fields,
                   load_reference(REF_VERSION[n]).dept_canonical)
    return {"links": len(links), "open": int((decisions.decision == "open").sum()) if len(decisions) else 0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=int, choices=[1, 2], required=True)
    args = ap.parse_args()
    print(run(args.run))


if __name__ == "__main__":
    main()
