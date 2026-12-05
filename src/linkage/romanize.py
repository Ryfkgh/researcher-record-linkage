"""Name normalisation and romanisation helpers.

Everything here is deterministic and has no knowledge of the synthetic generator's
random choices: it only encodes public romanisation conventions (Hanyu Pinyin,
Wade-Giles, Hong Kong Government Cantonese, Vietnamese diacritics).
"""
from __future__ import annotations

import re
import unicodedata

from pypinyin import Style, lazy_pinyin

# --------------------------------------------------------------------------- #
# Generic normalisation
# --------------------------------------------------------------------------- #

_APOSTROPHES = "'‘’ʼ`´"


def strip_accents(text: str) -> str:
    """Remove diacritics. Vietnamese đ/Đ is a separate letter, not d + accent, so map it."""
    text = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def norm_token(token: str) -> str:
    """Lower-case ASCII letters only: 'Ch'en' -> 'chen', 'Nguyễn' -> 'nguyen', 'Xiao-Ming' -> 'xiaoming'."""
    token = strip_accents(token).lower()
    for ap in _APOSTROPHES:
        token = token.replace(ap, "")
    return re.sub(r"[^a-z]", "", token)


# --------------------------------------------------------------------------- #
# Pinyin -> Wade-Giles (toneless, syllable level)
# --------------------------------------------------------------------------- #

_INITIALS = ["zh", "ch", "sh", "b", "p", "m", "f", "d", "t", "n", "l",
             "g", "k", "h", "j", "q", "x", "r", "z", "c", "s", "y", "w"]

_WG_INITIAL = {
    "b": "p", "p": "p'", "d": "t", "t": "t'", "g": "k", "k": "k'",
    "z": "ts", "c": "ts'", "zh": "ch", "ch": "ch'", "j": "ch", "q": "ch'",
    "x": "hs", "r": "j", "s": "s", "sh": "sh", "m": "m", "f": "f", "n": "n",
    "l": "l", "h": "h", "y": "y", "w": "w", "": "",
}

_WHOLE = {  # syllables whose Wade-Giles form is not rule-derived
    "zi": "tzu", "ci": "tz'u", "si": "ssu",
    "zhi": "chih", "chi": "ch'ih", "shi": "shih", "ri": "jih",
    "er": "erh", "e": "o", "yi": "i", "you": "yu", "ye": "yeh", "yan": "yen",
    "yong": "yung", "yu": "yü", "yue": "yüeh", "yuan": "yüan", "yun": "yün",
    "ge": "ko", "ke": "k'o", "he": "ho",
    "guo": "kuo", "kuo": "k'uo", "huo": "huo", "shuo": "shuo", "wo": "wo",
    "gui": "kuei", "kui": "k'uei",
}


def _split_initial(syl: str) -> tuple[str, str]:
    for ini in _INITIALS:
        if syl.startswith(ini) and len(syl) > len(ini):
            return ini, syl[len(ini):]
    return "", syl


def pinyin_to_wade_giles(syl: str) -> str:
    """Convert one toneless pinyin syllable ('zhang', 'xue', 'lü' or 'lv') to Wade-Giles."""
    syl = syl.lower().replace("v", "ü")
    if syl in _WHOLE:
        return _WHOLE[syl]
    ini, fin = _split_initial(syl)
    # j, q, x and y are always followed by ü even when pinyin writes u
    if ini in ("j", "q", "x") and fin.startswith("u"):
        fin = "ü" + fin[1:]
    if ini in ("j", "q", "x"):
        fin = fin.replace("iong", "iung")
    fin = {"ong": "ung", "uo": "o", "ie": "ieh", "üe": "üeh", "ian": "ien", "ue": "üeh"}.get(fin, fin)
    if fin == "e":
        fin = "o" if ini in ("g", "k", "h") else "e"
    if ini == "r" and fin == "ong":
        fin = "ung"
    return _WG_INITIAL[ini] + fin


_SURNAME_READING = {"曾": "zeng", "单": "shan", "区": "ou", "仇": "qiu", "解": "xie", "查": "zha",
                    "乐": "yue", "盖": "ge", "朴": "piao", "种": "chong", "缪": "miao", "覃": "qin"}


def hanzi_to_pinyin(hanzi: str) -> list[str]:
    """Toneless pinyin syllables for a run of Chinese characters. Keeps ü (lü, nü)."""
    return lazy_pinyin(hanzi, style=Style.NORMAL, v_to_u=True)


def surname_pinyin(hanzi: str) -> list[str]:
    """Surname readings differ from the everyday reading for some characters (曾 Zeng, 单 Shan, 区 Ou)."""
    if hanzi in _SURNAME_READING:
        return [_SURNAME_READING[hanzi]]
    return hanzi_to_pinyin(hanzi)


# --------------------------------------------------------------------------- #
# Tokenising a name as printed on a publication
# --------------------------------------------------------------------------- #

_INITIAL_RUN = re.compile(r"^(?:[A-Za-z]\.-?)+[A-Za-z]?\.?$")


def split_printed_name(raw: str) -> tuple[str | None, list[str], list[str]]:
    """Split a printed author name.

    Returns (family_if_known, tokens, initial_flags) where tokens are normalised
    words in printed order, initial_flags marks single-letter tokens, and
    family_if_known is set only for 'Family, Given' forms.
    Hyphenated given names stay one token ('Chih-Hao' -> 'chihhao');
    initial runs are split ('C.-H.' -> 'c', 'h').
    """
    family = None
    if "," in raw:
        fam_part, given_part = raw.split(",", 1)
        family = " ".join(norm_token(t) for t in fam_part.split() if norm_token(t))
        parts = fam_part.split() + given_part.split()
    else:
        parts = raw.split()
    tokens: list[str] = []
    flags: list[str] = []
    for part in parts:
        if _INITIAL_RUN.match(part) or (len(norm_token(part)) == 1):
            for letter in re.findall(r"[A-Za-z]", part):
                tokens.append(letter.lower())
                flags.append("I")
        else:
            t = norm_token(part)
            if t:
                tokens.append(t)
                flags.append("F")
    return family, tokens, flags
