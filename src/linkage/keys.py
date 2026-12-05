"""Expand each HR record into every family/given spelling it could appear under in print.

The HR register is the authoritative side: it often holds the name in Chinese characters
or with Vietnamese diacritics. Publications only carry a romanised string. So instead of
guessing what a printed string "really" is, we generate the plausible romanisations from
the authoritative record and look the printed tokens up against them.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import pandas as pd

from .romanize import hanzi_to_pinyin, norm_token, pinyin_to_wade_giles, strip_accents, surname_pinyin

ROOT = Path(__file__).resolve().parents[2]
_HAN = re.compile(r"[一-鿿]")


def _read(name: str) -> list[dict]:
    with open(ROOT / "reference" / name, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


SURNAME_TABLE = {r["hanzi"]: r for r in _read("surname_romanisations.csv")}
SURNAME_GROUPS: dict[str, set[str]] = {}
for _r in _read("surname_groups.csv"):
    SURNAME_GROUPS.setdefault(_r["group"], set()).add(_r["variant"])
GROUP_OF = {v: g for g, vs in SURNAME_GROUPS.items() for v in vs}
ALIASES: dict[str, set[str]] = {}
for _r in _read("given_name_aliases.csv"):
    ALIASES.setdefault(_r["formal"], set()).add(_r["alias"])


def _wg(syllables: list[str]) -> list[str]:
    return [norm_token(pinyin_to_wade_giles(s)) for s in syllables]


def split_native_chinese(native: str) -> tuple[str, str]:
    """Split 欧阳明 into (欧阳, 明): two-character surnames first, then one character."""
    if native[:2] in SURNAME_TABLE:
        return native[:2], native[2:]
    return native[:1], native[1:]


def family_variants(row: dict) -> dict[str, str]:
    """family key -> source label. 'official' and 'former' are what HR itself recorded."""
    out: dict[str, str] = {}
    off = norm_token(row["family_name"])
    out[off] = "official"
    if row.get("former_family_name"):
        out.setdefault(norm_token(row["former_family_name"]), "former")
    native = row.get("name_native") or ""
    if _HAN.search(native):
        fam_h, _ = split_native_chinese(native)
        syl = surname_pinyin(fam_h) if len(fam_h) == 1 else hanzi_to_pinyin(fam_h)
        out.setdefault(norm_token("".join(syl)), "pinyin")
        # polyphonic surnames (曾 Zeng/Ceng, 区 Ou/Qu): databases often use the everyday reading
        out.setdefault(norm_token("".join(hanzi_to_pinyin(fam_h))), "pinyin")
        out.setdefault("".join(_wg(syl)), "wade_giles")
        ref = SURNAME_TABLE.get(fam_h)
        if ref:
            out.setdefault(norm_token(ref["hong_kong"]), "hong_kong")
            out.setdefault(norm_token(ref["taiwan"]), "taiwan")
    elif native:
        out.setdefault(norm_token(native.split()[0]), "native")
    if off in GROUP_OF:
        for v in SURNAME_GROUPS[GROUP_OF[off]]:
            out.setdefault(v, "surname_group")
    return out


def given_variants(row: dict) -> dict[tuple[str, ...], str]:
    """Each variant is a tuple of normalised parts, so both the joined form and the initials can be compared."""
    out: dict[tuple[str, ...], str] = {}
    official = [norm_token(p) for p in re.split(r"[\s\-]+", row["given_name"]) if norm_token(p)]
    native = row.get("name_native") or ""
    english = norm_token(row.get("preferred_english_name") or "")

    def add(parts, label):
        parts = tuple(p for p in parts if p)
        if parts:
            out.setdefault(parts, label)

    add(official, "official")
    if _HAN.search(native):
        _, giv_h = split_native_chinese(native)
        syl = [norm_token(s) for s in hanzi_to_pinyin(giv_h)]
        add(syl, "pinyin")
        add(_wg(hanzi_to_pinyin(giv_h)), "wade_giles")
        if english:
            add([english] + official, "english_plus_official")
    elif native and " " in native:
        # Vietnamese: native order is Family Middle Given. Middle names are often dropped or moved.
        parts = [norm_token(p) for p in strip_accents(native).split()[1:]]
        if len(parts) >= 2:
            add(parts, "vn_middle_given")
            add(parts[-1:], "vn_given_only")
            add(parts[-1:] + parts[:-1], "vn_given_middle")
    if english:
        add([english], "english_name")
    if official and official[0] in ALIASES:
        for alias in ALIASES[official[0]]:
            add([alias] + official[1:], "nickname")
            add([alias], "nickname")
    if len(official) >= 2 and not _HAN.search(native) and not native:
        add(official[:1], "first_only")   # Western middle names are usually optional in print
    return out


def build_key_table(hr: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (family_keys, given_keys) long tables keyed by staff_id."""
    fam_rows, giv_rows = [], []
    for row in hr.fillna("").to_dict("records"):
        for key, src in family_variants(row).items():
            fam_rows.append({"staff_id": row["staff_id"], "family_key": key, "family_source": src})
        for parts, src in given_variants(row).items():
            giv_rows.append({"staff_id": row["staff_id"], "given_parts": "|".join(parts),
                             "given_key": "".join(parts), "given_initials": "".join(p[0] for p in parts),
                             "given_source": src})
    return pd.DataFrame(fam_rows), pd.DataFrame(giv_rows)
