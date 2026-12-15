import math

import harmoniq as hq

BELL = hq.Counts({"00": 512, "11": 512})


def test_totals_and_probabilities():
    assert BELL.total == 1024
    assert BELL.probability("00") == 0.5
    assert BELL.probability("01") == 0.0
    assert BELL.width == 2


def test_most_likely_and_ranking():
    counts = hq.Counts({"00": 10, "11": 90})
    assert counts.most_likely == "11"
    assert counts.ranked[0][0] == "11"
    assert counts.ranked[0][2] == 0.9


def test_bit_access():
    assert BELL.bit(0, "01") == 0
    assert BELL.bit(1, "01") == 1
    assert BELL.bit(5, "01") is None


def test_marginal():
    counts = hq.Counts({"000": 50, "011": 30, "101": 20})
    marginal = counts.marginal([0])
    assert marginal["0"] == 80
    assert marginal["1"] == 20


def test_expectation_z():
    counts = hq.Counts({"00": 80, "10": 20})
    assert counts.expectation_z(0) == 0.6
    assert counts.expectation_z(1) == 1.0


def test_parity():
    assert BELL.parity == 1.0
    assert hq.Counts({"01": 100}).parity == -1.0


def test_entropy():
    assert math.isclose(BELL.entropy, 1.0, abs_tol=1e-12)
    assert hq.Counts({"00": 1000}).entropy == 0.0


def test_histogram():
    text = BELL.histogram(10)
    assert "00" in text and "50.0%" in text


def test_empty_is_safe():
    empty = hq.Counts({})
    assert empty.total == 0
    assert empty.probabilities == {}
    assert empty.most_likely is None
    assert empty.entropy == 0.0
    assert empty.parity == 0.0
