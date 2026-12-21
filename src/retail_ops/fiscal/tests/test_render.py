from retail_ops.fiscal.render import WIDTH, render_receipt
from retail_ops.fiscal.tests.test_document import receipt


def test_slip_fields():
    slip = render_receipt(receipt())
    for expected in ("MK Markets", "123456789", "B1-000001", "Total", "11.40", "VAT 14%", "UUID"):
        assert expected in slip


def test_slip_width():
    slip = render_receipt(receipt())
    assert max(len(line) for line in slip.splitlines()) <= WIDTH


def _joined(slip):
    return "".join(slip.split())


def test_slip_uuids():
    first = receipt()
    second = receipt(previous_uuid=first["header"]["uuid"])
    slip = _joined(render_receipt(second))
    assert second["header"]["uuid"] in slip
    assert first["header"]["uuid"] in slip


def test_reprint():
    original = receipt()
    reprint = render_receipt(original, reprint=True)
    assert "REPRINT" in reprint
    assert original["header"]["uuid"] in _joined(reprint)
    assert reprint.replace("REPRINT\n", "") != ""
