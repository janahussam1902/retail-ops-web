"""Send pending receipts to ETA and read back what happened to the sent ones."""
import json
import logging
from collections import Counter
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .eta import Credentials, EtaClient, EtaError
from .models import FiscalDocument, PosDevice

logger = logging.getLogger("retail_ops.eta")

# ETA takes 500 receipts and 1.5 MB in one submission
MAX_RECEIPTS = 500
MAX_BYTES = 1_400_000
STATES = {"valid": "accepted", "invalid": "rejected", "cancelled": "rejected"}
WAITING = ("pending", "submitted")


def _error_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)[:500]


class ReceiptSender:
    def __init__(
        self, session: Session, client: EtaClient, credentials: dict[str, Credentials]
    ) -> None:
        self.session = session
        self.client = client
        self.credentials = credentials

    def run(self) -> Counter:
        waiting = select(FiscalDocument.device_id).where(FiscalDocument.state.in_(WAITING))
        devices = self.session.scalars(
            select(PosDevice).where(PosDevice.id.in_(waiting)).order_by(PosDevice.id)
        ).all()
        self.session.commit()
        counts: Counter = Counter()
        for device in devices:
            credentials = self.credentials.get(device.serial_number)
            if credentials is None:
                logger.error("eta_unknown_device", extra={"device": device.serial_number})
                counts["failed_devices"] += 1
                continue
            try:
                counts += self._run_device(device, credentials)
            except EtaError as exc:
                self.session.rollback()
                logger.error(
                    "eta_failed", extra={"device": device.serial_number, "error": str(exc)}
                )
                counts["failed_devices"] += 1
        return counts

    def _run_device(self, device: PosDevice, credentials: Credentials) -> Counter:
        token = self.client.token(
            device.serial_number, device.os_version, device.model_framework, credentials
        )
        counts = self._read_results(token, device.id)
        while batch := self._next_batch(device.id):
            counts += self._send(token, batch)
        return counts

    def _documents(self, device_id: int, state: str) -> list[FiscalDocument]:
        return list(
            self.session.scalars(
                select(FiscalDocument)
                .where(FiscalDocument.device_id == device_id, FiscalDocument.state == state)
                .order_by(FiscalDocument.sequence_no)
                .limit(MAX_RECEIPTS)
            )
        )

    def _next_batch(self, device_id: int) -> list[FiscalDocument]:
        batch, size = [], 0
        for document in self._documents(device_id, "pending"):
            size += len(document.payload.encode())
            if batch and size > MAX_BYTES:
                break
            batch.append(document)
        return batch

    def _send(self, token: str, batch: list[FiscalDocument]) -> Counter:
        for document in batch:
            document.attempts += 1
        # saved first, so a crash after ETA took the receipts is noticed on the next run
        self.session.commit()
        try:
            answer = self.client.submit(token, [document.payload for document in batch])
        except EtaError as exc:
            for document in batch:
                document.last_error = str(exc)[:500]
            self.session.commit()
            raise
        accepted = {row.get("uuid") for row in answer.get("acceptedDocuments") or []}
        rejected = {
            row.get("uuid"): row.get("error") for row in answer.get("rejectedDocuments") or []
        }
        if not all(document.uuid in accepted or document.uuid in rejected for document in batch):
            raise EtaError("the answer does not list every receipt")
        counts: Counter = Counter()
        for document in batch:
            if document.uuid in accepted:
                document.state = "submitted"
                document.submission_uuid = answer.get("submissionUUID")
                document.submitted_at = datetime.now(UTC)
                document.last_error = None
            else:
                self._reject(token, document, rejected[document.uuid])
            counts[document.state] += 1
        self.session.commit()
        return counts

    def _reject(self, token: str, document: FiscalDocument, error: object) -> None:
        # an earlier try may have arrived without us getting the answer
        if document.attempts > 1 and self.client.receipt_status(token, document.uuid) == "valid":
            document.state = "accepted"
            document.last_error = None
            return
        document.state = "rejected"
        document.last_error = _error_text(error)

    def _read_results(self, token: str, device_id: int) -> Counter:
        counts: Counter = Counter()
        documents = {document.uuid: document for document in self._documents(device_id, "submitted")}
        for submission in sorted({d.submission_uuid or "" for d in documents.values()}):
            for row in self.client.submission(token, submission):
                document = documents.get(row.get("uuid"))
                state = STATES.get(str(row.get("status") or "").lower())
                if document is None or state is None:
                    continue
                document.state = state
                document.last_error = None if state == "accepted" else _error_text(row)
                counts[state] += 1
            self.session.commit()
        return counts
