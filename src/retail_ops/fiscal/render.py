"""Print layout of a stored receipt."""
WIDTH = 42


def _rule(character: str = "-") -> str:
    return character * WIDTH


def _row(left: str, right: str) -> str:
    space = WIDTH - len(left) - len(right)
    if space < 1:
        return f"{left}\n{right.rjust(WIDTH)}"
    return f"{left}{' ' * space}{right}"


def _money(amount: float) -> str:
    return f"{amount:.2f}"


def _tax_by_rate(payload: dict) -> dict[float, float]:
    totals: dict[float, float] = {}
    for item in payload.get("itemData", []):
        for tax in item.get("taxableItems", []):
            totals[tax["rate"]] = totals.get(tax["rate"], 0) + tax["amount"]
    return totals


def render_receipt(payload: dict, *, reprint: bool = False) -> str:
    header = payload["header"]
    seller = payload["seller"]
    address = seller.get("branchAddress", {})
    title = "Return" if payload["documentType"]["receiptType"] == "r" else "Receipt"

    lines = [
        seller.get("companyTradeName", ""),
        f"RIN {seller.get('rin', '')}  {seller.get('branchCode', '')}",
        ", ".join(
            part
            for part in (
                address.get("buildingNumber"),
                address.get("street"),
                address.get("regionCity"),
                address.get("governate"),
            )
            if part
        ),
        f"Device {seller.get('deviceSerialNumber', '')}",
        _rule("="),
        f"{title} {header.get('receiptNumber', '')}",
        header.get("dateTimeIssued", ""),
    ]
    if reprint:
        lines.append("REPRINT")

    lines.append(_rule())
    for item in payload.get("itemData", []):
        lines.append(item.get("description", ""))
        lines.append(
            _row(
                f"{item.get('quantity')} x {_money(item.get('unitPrice', 0))}",
                _money(item.get("totalSale", 0)),
            )
        )

    lines.append(_rule())
    for rate, amount in _tax_by_rate(payload).items():
        lines.append(_row(f"VAT {rate:g}%", _money(amount)))
    lines.append(_row("Total", _money(payload.get("totalAmount", 0))))
    lines.append(_row("Net", _money(payload.get("netAmount", 0))))
    lines.append(_rule("="))
    for label, value in (
        ("UUID", header.get("uuid", "")),
        ("Prev", header.get("previousUUID") or "-"),
    ):
        text = f"{label} {value}"
        while text:
            lines.append(text[:WIDTH])
            text = text[WIDTH:]
    return "\n".join(lines)
