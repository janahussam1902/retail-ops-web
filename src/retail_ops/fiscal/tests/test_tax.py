import pytest

from retail_ops.fiscal.tax import extract, line_gross


def test_standard_rate():
    line = extract(1140, 1400)
    assert (line.net_minor, line.tax_minor) == (1000, 140)


def test_reduced_rate():
    line = extract(1050, 500)
    assert (line.net_minor, line.tax_minor) == (1000, 50)


def test_zero_rate():
    for rate in (None, 0):
        line = extract(2500, rate)
        assert (line.net_minor, line.tax_minor) == (2500, 0)


@pytest.mark.parametrize("gross,rate,expected_net", [(1, 1400, 1), (7, 1400, 6), (57, 1400, 50)])
def test_rounding(gross, rate, expected_net):
    assert extract(gross, rate).net_minor == expected_net


def test_fractional_quantity():
    assert line_gross(1350, 1000) == 1350
    assert line_gross(1000, 1999) == 1999
