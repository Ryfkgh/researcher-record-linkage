import pytest

from linkage.match import orcid_valid
from linkage.romanize import norm_token, pinyin_to_wade_giles, split_printed_name, strip_accents


@pytest.mark.parametrize("pinyin,wg", [
    ("zhang", "chang"), ("xiao", "hsiao"), ("qing", "ch'ing"), ("zhi", "chih"), ("guo", "kuo"),
    ("cui", "ts'ui"), ("rong", "jung"), ("xue", "hsüeh"), ("jun", "chün"), ("si", "ssu"), ("zi", "tzu"),
    ("ci", "tz'u"), ("jian", "chien"), ("he", "ho"), ("dong", "tung"), ("cai", "ts'ai"), ("zeng", "tseng"),
    ("xie", "hsieh"), ("yong", "yung"), ("ri", "jih"), ("er", "erh"), ("luo", "lo"), ("gui", "kuei"),
    ("xiong", "hsiung"), ("lü", "lü"), ("lv", "lü"),
])
def test_wade_giles(pinyin, wg):
    assert pinyin_to_wade_giles(pinyin) == wg


def test_vietnamese_d_is_a_letter_not_an_accent():
    assert strip_accents("Đặng Văn Đức") == "Dang Van Duc"


def test_norm_token_drops_apostrophes_and_hyphens():
    assert norm_token("Ch'en") == "chen"
    assert norm_token("Chih-Hao") == "chihhao"
    assert norm_token("Nguyễn") == "nguyen"


def test_split_printed_name_forms():
    assert split_printed_name("Chang, C.-H.") == ("chang", ["chang", "c", "h"], ["F", "I", "I"])
    assert split_printed_name("J. A. Smith") == (None, ["j", "a", "smith"], ["I", "I", "F"])
    assert split_printed_name("Hùng Nguyễn Văn")[1] == ["hung", "nguyen", "van"]


def test_orcid_check_digit():
    assert orcid_valid("0000-0002-1825-0097")          # ORCID's documented example iD
    assert not orcid_valid("0000-0002-1825-0079")      # two digits transposed
    assert orcid_valid("0000-0002-1825-002X")          # X check digit
