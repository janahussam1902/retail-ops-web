"""HTTP client for the ETA e-receipt API.

https://sdk.invoicing.eta.gov.eg/ereceiptapi/
"""
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

# login host, API host
HOSTS = {
    "preprod": ("id.preprod.eta.gov.eg", "api.preprod.invoicing.eta.gov.eg"),
    "production": ("id.eta.gov.eg", "api.invoicing.eta.gov.eg"),
}
TIMEOUT_SECONDS = 30


class EtaError(Exception):
    """ETA refused the request or could not be reached."""


class EtaNotFoundError(EtaError):
    pass


@dataclass(frozen=True)
class Credentials:
    client_id: str
    client_secret: str
    preshared_key: str = ""


class EtaClient:
    def __init__(self, identity: httpx.URL, api: httpx.URL) -> None:
        self.identity = identity
        self.api = api
        self.http = httpx.Client(timeout=TIMEOUT_SECONDS)

    def token(
        self, serial: str, os_version: str, model_framework: str, credentials: Credentials
    ) -> str:
        answer = self._call(
            "POST",
            self.identity.join("/connect/token"),
            data={
                "grant_type": "client_credentials",
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
            },
            headers={
                "posserial": serial,
                "pososversion": os_version,
                "posmodelframework": model_framework,
                "presharedkey": credentials.preshared_key,
            },
        )
        try:
            return answer["access_token"]
        except KeyError as exc:
            raise EtaError("the login answer has no token") from exc

    def submit(self, token: str, payloads: list[str]) -> dict[str, Any]:
        # joined as text, the UUID of a receipt depends on the order of its keys
        body = '{"receipts":[' + ",".join(payloads) + '],"signatures":[]}'
        return self._call(
            "POST",
            self.api.join("/api/v1/receiptsubmissions"),
            content=body.encode(),
            headers={"Content-Type": "application/json", **_bearer(token)},
        )

    def submission(self, token: str, submission_uuid: str) -> list[dict[str, Any]]:
        """Receipts of one submission with their status."""
        path = f"/api/v1/receiptsubmissions/{quote(submission_uuid, safe='')}/details"
        receipts: list[dict[str, Any]] = []
        page = pages = 1
        while page <= pages:
            answer = self._call(
                "GET",
                self.api.join(path),
                params={"PageNo": page, "PageSize": 100},
                headers=_bearer(token),
            )
            receipts += answer.get("receipts") or []
            pages = int((answer.get("metadata") or {}).get("totalPages") or 1)
            page += 1
        return receipts

    def receipt_status(self, token: str, uuid: str) -> str | None:
        """Status of a receipt, None if ETA does not have it."""
        url = self.api.join(f"/api/v1/receipts/{uuid}/details")
        try:
            answer = self._call("GET", url, headers=_bearer(token))
        except EtaNotFoundError:
            return None
        return str((answer.get("receipt") or answer).get("status") or "").lower()

    def _call(self, method: str, url: httpx.URL, **options: Any) -> dict[str, Any]:
        try:
            response = self.http.request(method, url, **options)
            if response.status_code == 404:
                raise EtaNotFoundError(f"404 {url.path}")
            if not response.is_success:
                raise EtaError(f"{response.status_code} {response.text[:400]}")
            answer = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise EtaError(f"{type(exc).__name__}: {exc}") from exc
        if not isinstance(answer, dict):
            raise EtaError("the answer is not an object")
        return answer


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
