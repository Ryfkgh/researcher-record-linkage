"""Resolve the exception queue with written rules, and log every decision with its rationale.

Rules (each decision in decisions.csv names its rule):
  R1 HR_DUPLICATE        link to the staff ID whose employment covers the publication date; tell HR
  R2 INVALID_ORCID       ignore the ORCID (fails its check digit); link only if the rest is decisive
  R3 IDENTIFIER_CONFLICT never link; send to the research office
  R4 AMBIGUOUS           open; co-authorship is offered as a hint only
  R5 LOW_CONFIDENCE      link if the candidate has co-published with other HVU authors on the output
  R6 LOW_CONFIDENCE      link an initial-only name if it is the only such staff member in that department
  R7 LOW_CONFIDENCE      full name but no affiliation: open with a suggested link
  R8 LOW_CONFIDENCE      otherwise leave unlinked; re-tested next run

These rules are the judgement calls an analyst makes when working the queue by hand,
written down so they are applied the same way every month and can be audited.
Anything the rules cannot settle stays OPEN for a person (usually: ask the author for an ORCID).
"""
from __future__ import annotations

from collections import defaultdict

import pandas as pd

from .match import AUTO, MARGIN, hr_duplicate_groups


def coauthor_index(links: pd.DataFrame, b: pd.DataFrame) -> dict[str, set[str]]:
    """staff_id -> set of staff_ids they have co-published with, from confident links only."""
    lk = links.merge(b[["record_id", "output_id"]], on="record_id")
    by_output = lk.groupby("output_id")["staff_id"].apply(set)
    idx: dict[str, set[str]] = defaultdict(set)
    for staff in by_output:
        for s in staff:
            idx[s] |= staff - {s}
    return idx


def resolve(classified: pd.DataFrame, pairs: pd.DataFrame, hr: pd.DataFrame, b: pd.DataFrame, run: int
            ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return (links, decisions, source_issues)."""
    auto = classified[classified.outcome == "auto_link"][["record_id", "staff_id", "score"]].assign(method="auto")
    co = coauthor_index(auto, b)
    rec_output = b.set_index("record_id")["output_id"]
    output_staff = auto.merge(b[["record_id", "output_id"]], on="record_id").groupby("output_id")["staff_id"].apply(set)
    dup = hr_duplicate_groups(hr)
    hr_i = hr.set_index("staff_id")
    pairs_by_rec = {k: g.sort_values("score", ascending=False) for k, g in pairs.groupby("record_id")}

    decisions, issues, new_links = [], [], []

    def decide(row, decision, staff_id, rule, rationale):
        decisions.append({"run": run, "record_id": row.record_id, "exception": row.exception,
                          "candidates": row.candidates, "decision": decision, "staff_id": staff_id,
                          "rule": rule, "rationale": rationale})
        if decision == "link":
            new_links.append({"record_id": row.record_id, "staff_id": staff_id,
                              "score": row.score, "method": f"review:{rule}"})

    def coauthor_support(rid: str, staff_id: str) -> int:
        others = output_staff.get(rec_output[rid], set()) - {staff_id}
        return len(others & co.get(staff_id, set()))

    for row in classified[classified.outcome == "exception"].itertuples():
        g = pairs_by_rec[row.record_id]
        top = g.iloc[0]
        exc = row.exception

        if exc == "HR_DUPLICATE":
            same = g[g.staff_id.map(lambda s: dup.get(s) == dup.get(top.staff_id))]
            in_period = same[same.in_period]
            pick = (in_period if len(in_period) else same).sort_values("hr_start_date").iloc[-1]
            decide(row, "link", pick.staff_id, "R1",
                   f"Same person under {len(same)} staff IDs ({', '.join(same.staff_id)}); linked to the record "
                   f"whose employment covers {pick.pub_date}.")
            issues.append({"run": run, "issue": "possible_duplicate_staff_id", "owner": "HR",
                           "ref": "|".join(sorted(same.staff_id)),
                           "detail": "Same name and date of birth on more than one staff ID (rehire?)"})

        elif exc == "INVALID_ORCID":
            alt = g.assign(s2=g.name_score + g.w_email).sort_values("s2", ascending=False)
            a0 = alt.iloc[0]
            margin = a0.s2 - (alt.iloc[1].s2 if len(alt) > 1 else -99)
            if a0.s2 >= AUTO and margin >= MARGIN:
                decide(row, "link", a0.staff_id, "R2",
                       f"ORCID {top.orcid} fails the check digit, so it was ignored; name, affiliation and dates "
                       f"alone score {a0.s2:.1f} with a clear margin.")
            else:
                decide(row, "open", "", "R2",
                       f"ORCID {top.orcid} fails the check digit and the remaining evidence is not decisive.")
            issues.append({"run": run, "issue": "orcid_fails_check_digit", "owner": "Research office",
                           "ref": row.record_id, "detail": f"{top.orcid} on '{top.author_name}' (likely a typo)"})

        elif exc == "IDENTIFIER_CONFLICT":
            id_rows = g[(g.w_orcid > 0) | (g.w_email > 0)]
            named = g[~g.given_match.isin(["mismatch", "no_name_match"])].sort_values("name_score", ascending=False)
            who = ", ".join(id_rows.staff_id) or "nobody on the register"
            if named.empty:
                text = (f"ORCID/e-mail points to {who}, but '{top.author_name}' matches no spelling held for them. "
                        "Possibly a spelling the reference tables lack: confirm, then add it so it links next time.")
                detail = f"'{top.author_name}' -> identifier {who}, no name match"
            else:
                text = (f"Printed name fits {named.iloc[0].staff_id} but the ORCID/e-mail on the record belongs to "
                        f"{who}. Not linked; which one is wrong has to be confirmed at source.")
                detail = f"'{top.author_name}' name -> {named.iloc[0].staff_id}, identifier -> {who}"
            decide(row, "open", "", "R3", text)
            issues.append({"run": run, "issue": "identifier_conflict", "owner": "Research office",
                           "ref": row.record_id, "detail": detail})

        elif exc == "AMBIGUOUS":
            tied = g[g.score >= top.score - MARGIN]
            support = {s: coauthor_support(row.record_id, s) for s in tied.staff_id}
            best = max(support.values())
            winners = [s for s, v in support.items() if v > 0]
            # Co-authorship is only a hint here: two namesakes in one department share co-authors too
            # (tested against the synthetic truth, auto-linking on it was right only 1 time in 3).
            hint = (f" Co-authorship points to {winners[0]} ({best} shared co-author(s)); use it as a hint only."
                    if len(winners) == 1 else "")
            decide(row, "open", "", "R4",
                   f"{len(tied)} staff fit equally ({', '.join(tied.staff_id)}). Needs an ORCID or the author's "
                   f"confirmation.{hint}")

        elif exc == "LOW_CONFIDENCE":
            others = g[g.staff_id != top.staff_id]
            runner_up = others.score.max() if len(others) else -99
            sup = coauthor_support(row.record_id, top.staff_id)
            hr_row = hr_i.loc[top.staff_id]
            if sup > 0 and top.score - runner_up >= MARGIN:
                decide(row, "link", top.staff_id, "R5",
                       f"Weak name evidence ({top.given_match} given name, affiliation {top.inst.lower()}), "
                       f"but {top.staff_id} has co-published with {sup} other HVU author(s) on this output.")
            elif (top.inst == "HVU" and top.w_dept > 0 and top.given_match.startswith("initial")
                  and top.in_period and runner_up < top.score - MARGIN):
                decide(row, "link", top.staff_id, "R6",
                       f"Initial only, but {top.staff_id} ({hr_row.family_name}, {hr_row.given_name}) is the "
                       f"only staff member with that surname and initial in {hr_row.department_code} at the time.")
            elif (top.inst == "missing" and top.given_match in ("exact", "fuzzy")
                  and runner_up < top.score - MARGIN):
                decide(row, "open", "", "R7",
                       f"Full name matches {top.staff_id} only, but the record has no affiliation, so a namesake "
                       f"elsewhere cannot be ruled out. Suggested link {top.staff_id}; confirm before linking.")
            else:
                decide(row, "no_link", "", "R8",
                       "Evidence too weak to link (initials only without affiliation, or other candidates "
                       "close); left unlinked and re-tested next run.")

    links = pd.concat([auto, pd.DataFrame(new_links)], ignore_index=True)
    return links, pd.DataFrame(decisions), pd.DataFrame(issues)
