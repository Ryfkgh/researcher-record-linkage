"""Score the pipeline against the generator's ground truth, next to a naive exact-name baseline.

Only possible because the data are synthetic. A link counts as correct when it points to the
right person; for rehired staff with two IDs either ID counts (choosing between them is the
R1 rule's job and is reported separately in the quality report).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .report import ACCENT, GRID, MUTED, _md, _style
from .romanize import norm_token

ROOT = Path(__file__).resolve().parents[2]
ORIGIN_LABEL = {"cn": "Mainland Chinese", "hk": "Hong Kong", "tw": "Taiwanese", "vn": "Vietnamese",
                "kr": "Korean", "west": "Western"}


def naive_links(run_dir: Path) -> pd.DataFrame:
    """Exact match of the printed name to HR 'Given Family' or 'Family Given' (with or without middle
    names), accents/case/punctuation ignored. Links only when exactly one staff member has that name."""
    hr = pd.read_csv(run_dir / "hr_staff.csv", dtype=str).fillna("")
    b = pd.read_csv(run_dir / "research_outputs.csv", dtype=str).fillna("")
    key = lambda s: "".join(norm_token(t) for t in s.replace(",", " ").split())
    first = hr.given_name.str.split().str[0].fillna("")
    keys = pd.concat([
        pd.DataFrame({"k": (g + " " + hr.family_name).map(key), "staff_id": hr.staff_id}) for g in (hr.given_name, first)
    ] + [
        pd.DataFrame({"k": (hr.family_name + " " + g).map(key), "staff_id": hr.staff_id}) for g in (hr.given_name, first)
    ]).drop_duplicates()
    unique = keys.groupby("k").staff_id.agg(lambda s: s.iloc[0] if s.nunique() == 1 else None).dropna()
    bk = b.assign(k=b.author_name.map(key))
    bk["staff_id"] = bk.k.map(unique)
    return bk.dropna(subset=["staff_id"])[["record_id", "staff_id"]]


def evaluate() -> None:
    truth = pd.read_csv(ROOT / "truth" / "record_truth.csv", dtype=str).fillna("")
    person = pd.read_csv(ROOT / "truth" / "staff_truth.csv", dtype=str).set_index("staff_id").person_id
    out = ROOT / "output"
    lines = ["# Evaluation against ground truth\n",
             "The generator wrote down who every author record really is (`truth/`). The pipeline never reads it; "
             "this script compares the pipeline's final links with it. A *staff record* is an author record that "
             "belongs to someone on the HR register.\n"]
    summary = []
    by_origin_rows = []
    for run in (1, 2):
        run_dir = ROOT / "data" / f"run{run}"
        b = pd.read_csv(run_dir / "research_outputs.csv", dtype=str)
        t = truth[truth.record_id.isin(b.record_id)]
        staff_t = t[t.kind == "staff"]
        for name, links in (("Naive exact name", naive_links(run_dir)),
                            ("This pipeline", pd.read_csv(out / f"run{run}" / "links.csv", dtype=str))):
            m = links.merge(t, on="record_id", suffixes=("", "_true"))
            correct = m.staff_id.map(person) == m.person_id
            ok_ids = set(m.loc[correct, "record_id"])
            summary.append({"run": run, "method": name, "links": len(m),
                            "precision": f"{correct.mean():.1%}",
                            "recall (staff records)": f"{staff_t.record_id.isin(ok_ids).mean():.1%}",
                            "wrong links": int((~correct).sum())})
            if run == 2:
                for o, g in staff_t.groupby("origin"):
                    by_origin_rows.append({"origin": ORIGIN_LABEL[o], "method": name, "records": len(g),
                                           "recall": g.record_id.isin(ok_ids).mean()})
        dec = pd.read_csv(out / f"run{run}" / "decisions.csv", dtype=str).fillna("")
        if run == 2:
            open_ = dec[dec.decision == "open"].merge(t, on="record_id", suffixes=("", "_true"))
            wrong = pd.read_csv(out / "run2" / "links.csv", dtype=str).merge(t, on="record_id", suffixes=("", "_true"))
            wrong = wrong[wrong.staff_id.map(person) != wrong.person_id]
            missed = staff_t[~staff_t.record_id.isin(pd.read_csv(out / "run2" / "links.csv", dtype=str).record_id)
                             & ~staff_t.record_id.isin(open_.record_id)]
    lines += ["## Overall\n", _md(pd.DataFrame(summary))]
    bo = pd.DataFrame(by_origin_rows)
    piv = bo.pivot(index="origin", columns="method", values="recall").reindex(
        [ORIGIN_LABEL[k] for k in ("cn", "hk", "tw", "vn", "kr", "west")])
    n = bo.drop_duplicates("origin").set_index("origin").records
    tab = piv.apply(lambda c: c.map(lambda v: f"{v:.1%}")).assign(records=n).reset_index()
    lines += ["## Recall by name origin (run 2)\n",
              "Share of staff records linked to the right person.\n", _md(tab),
              "![recall by origin](figures/recall_by_origin.png)\n"]

    fig, ax = plt.subplots(figsize=(6.4, 3.3), dpi=150)
    y = range(len(piv))
    ax.barh([i + 0.2 for i in y], piv["Naive exact name"] * 100, height=0.38, color="#c7c7cc", label="Naive exact name")
    ax.barh([i - 0.2 for i in y], piv["This pipeline"] * 100, height=0.38, color=ACCENT, label="This pipeline")
    ax.set_yticks(list(y), piv.index)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Staff records linked to the right person (%)", color=MUTED, fontsize=9)
    ax.legend(frameon=False, fontsize=8, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    _style(ax)
    fig.tight_layout()
    (out / "figures").mkdir(exist_ok=True)
    fig.savefig(out / "figures" / "recall_by_origin.png")
    plt.close(fig)

    lines += ["## Where the remaining errors are (run 2)\n",
              f"**Wrong links: {len(wrong)}.** By type of author: "
              + ", ".join(f"{k} {v}" for k, v in wrong.kind.value_counts().items()) + ". "
              "Students who share a staff member's name *and* department look identical to that staff member "
              "without an ORCID; the generator plants a few such pairs on purpose.\n",
              f"**Open queue: {len(open_)}** records, of which {int((open_.kind == 'staff').sum())} are staff. "
              "These are left for a person, with a suggested link where one exists.\n",
              f"**Staff records neither linked nor open: {len(missed)}.** By how the name was printed:\n",
              _md(missed.print_style.str.replace(r"\+.*", "", regex=True).value_counts().head(8)
                  .rename_axis("print style").reset_index(name="records")),
              "`unmodelled_spelling` are Hokkien/Teochew and legacy spellings (Tan, Lim, Tchang...) that the "
              "reference tables deliberately do not contain, to show what happens when real data holds a "
              "spelling nobody anticipated: the record is not linked rather than linked wrongly.\n"]
    (out / "evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[:6]))


if __name__ == "__main__":
    evaluate()
