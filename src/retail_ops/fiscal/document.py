"""Build the ETA e-receipt v1.2 and its UUID.

https://sdk.invoicing.eta.gov.eg/documents/receipt-v1-2/
https://sdk.invoicing.eta.gov.eg/document-serialization-approach/
"""
import hashlib
import json

RECEIPT_TYPES = {"sale": "s", "return": "r"}
TYPE_VERSION = "1.2"


def serialize(value: object) -> str:
    """Names in upper case, names and values quoted, an array name before each item."""
    if not isinstance(value, dict):
        # numbers as they are written in the JSON
        return f'"{value if isinstance(value, str) else json.dumps(value)}"'
    parts = []
    for key, item in value.items():
        name = f'"{key.upper()}"'
        parts.append(name)
        if isinstance(item, list):
            parts.extend(name + serialize(entry) for entry in item)
        else:
            parts.append(serialize(item))
    return "".join(parts)


def receipt_uuid(payload: dict) -> str:
    body = {**payload, "header": {**payload["header"], "uuid": ""}}
    return hashlib.sha256(serialize(body).encode("utf-8")).hexdigest()


def build_receipt(
    *,
    kind: str,
    receipt_number: str,
    issued_at: str,
    body: dict,
    previous_uuid: str | None,
    reference_uuid: str | None = None,
) -> dict:
    reference = {"referenceUUID": reference_uuid} if reference_uuid else {}
    payload = {
        "header": {
            "dateTimeIssued": issued_at,
            "receiptNumber": receipt_number,
            "uuid": "",
            "previousUUID": previous_uuid or "",
            **reference,
            "currency": "EGP",
        },
        "documentType": {"receiptType": RECEIPT_TYPES[kind], "typeVersion": TYPE_VERSION},
        **body,
    }
    payload["header"]["uuid"] = receipt_uuid(payload)
    return payload
