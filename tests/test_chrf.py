import pytest

from sdvet.chrf import chrf, pairwise_agreement


def test_identical_strings_score_one():
    assert chrf("Tere hommikust", "Tere hommikust") == pytest.approx(1.0)


def test_disjoint_strings_score_zero():
    assert chrf("aaaa", "zzzz") == 0.0


def test_whitespace_is_ignored():
    assert chrf("Tere hommikust", "Terehommikust") == pytest.approx(1.0)


def test_closer_strings_score_higher():
    ref = "Punane õun korvis"
    assert chrf("Punane õun korvis!", ref) > chrf("Roheline pirn kotis", ref) > 0


def test_empty_strings():
    assert chrf("", "") == 1.0
    assert chrf("abc", "") == 0.0


def test_pairwise_agreement_row_and_per_candidate():
    row, per = pairwise_agreement({1: "Sinine kast", 2: "Sinine kast", 3: "Sinine kast"})
    assert row == pytest.approx(1.0)
    assert per == {1: pytest.approx(1.0), 2: pytest.approx(1.0), 3: pytest.approx(1.0)}

    row, per = pairwise_agreement({1: "Sinine kast", 2: "Sinine kast", 3: "Kollane kott"})
    assert per[3] < per[1] == pytest.approx(per[2])
    assert 0 < row < 1


def test_pairwise_agreement_needs_two_drafts():
    assert pairwise_agreement({1: "Sinine kast"}) == (None, {})
