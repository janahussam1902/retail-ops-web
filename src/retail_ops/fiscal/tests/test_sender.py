import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

import httpx
import pytest

from conftest import requires_postgres
from retail_ops.cli import send_receipts
from retail_ops.core.config import Settings
from retail_ops.core.db import session_scope
from retail_ops.fiscal import sender
from retail_ops.fiscal.document import receipt_uuid
from retail_ops.fiscal.eta import Credentials, EtaClient
from retail_ops.fiscal.models import FiscalDocument, PosDevice
from retail_ops.fiscal.sender import ReceiptSender
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService


class FakeEta(HTTPServer):
    """Answers as the ETA SDK describes."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.logins = []
        self.batches = []
        self.refused = set()
        self.known = {}
        self.lose_answer = False

    @property
    def url(self):
        return httpx.URL(scheme="http", host="127.0.0.1", port=self.server_port)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path == "/connect/token":
            self.server.logins.append((self.headers, parse_qs(body)))
            return self.answer(200, {"access_token": "t", "expires_in": 3600})
        assert self.headers["Authorization"] == "Bearer t"
        receipts = json.loads(body)["receipts"]
        if self.server.lose_answer:
            self.server.known.update({r["header"]["uuid"]: "Valid" for r in receipts})
            return self.answer(500, {"error": {"message": "try later"}})
        self.server.batches.append(receipts)
        accepted, rejected = [], []
        for receipt in receipts:
            uuid = receipt["header"]["uuid"]
            if uuid in self.server.known or uuid in self.server.refused:
                rejected.append({"uuid": uuid, "error": {"message": "refused"}})
            else:
                accepted.append({"uuid": uuid})
                self.server.known[uuid] = "Submitted"
        answer = {"acceptedDocuments": accepted, "rejectedDocuments": rejected}
        return self.answer(202, {"submissionUUID": "SUB1", **answer})

    def do_GET(self):
        if "/receiptsubmissions/SUB1/details" in self.path:
            rows = [{"uuid": uuid, "status": s} for uuid, s in self.server.known.items()]
            page = 2 if "PageNo=2" in self.path else 1
            return self.answer(
                200, {"receipts": rows[page - 1 :: 2], "metadata": {"totalPages": 2}}
            )
        uuid = self.path.split("/")[4]
        if uuid not in self.server.known:
            return self.answer(404, {})
        return self.answer(200, {"receipt": {"uuid": uuid, "status": self.server.known[uuid]}})


@pytest.fixture()
def eta():
    server = FakeEta()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture()
def receipts(engine, seeded):
    with session_scope() as session:
        session.add(
            PosDevice(location_id=seeded["branch_id"], serial_number="POS-1", os_version="os")
        )
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 50, None, None, "t"
        )
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "c@example.com", 0).id
        for _ in range(3):
            pos.create_sale(
                shift,
                [{"product_id": seeded["product_id"], "quantity": 1}],
                [{"method": "cash", "amount_minor": 500}],
                "c@example.com",
            )
    return [row.uuid for row in saved()]


def saved():
    with session_scope() as session:
        return session.query(FiscalDocument).order_by(FiscalDocument.id).all()


def states():
    return [row.state for row in saved()]


def send(eta, serial="POS-1"):
    with session_scope() as session:
        credentials = {serial: Credentials("id", "secret", "key")}
        return ReceiptSender(session, EtaClient(eta.url, eta.url), credentials).run()


def test_send_and_read_results(eta, receipts):
    assert send(eta) == {"submitted": 3}
    headers, form = eta.logins[0]
    assert (headers["posserial"], headers["pososversion"], headers["presharedkey"]) == (
        "POS-1", "os", "key"
    )
    assert form["grant_type"] == ["client_credentials"]
    assert form["client_secret"] == ["secret"]
    sent = eta.batches[0]
    assert [receipt["header"]["uuid"] for receipt in sent] == receipts
    assert all(receipt_uuid(receipt) == receipt["header"]["uuid"] for receipt in sent)
    assert states() == ["submitted"] * 3

    eta.known.update({receipts[0]: "Valid", receipts[1]: "Invalid"})
    assert send(eta) == {"accepted": 1, "rejected": 1}
    assert states() == ["accepted", "rejected", "submitted"]
    assert "Invalid" in saved()[1].last_error
    assert len(eta.batches) == 1


def test_rejected_at_once(eta, receipts):
    eta.refused.add(receipts[1])
    send(eta)
    assert states() == ["submitted", "rejected", "submitted"]
    assert "refused" in saved()[1].last_error


def test_lost_answer_is_not_a_rejection(eta, receipts):
    eta.lose_answer = True
    assert send(eta) == {"failed_devices": 1}
    assert states() == ["pending"] * 3
    assert "500" in saved()[0].last_error
    eta.lose_answer = False
    send(eta)
    assert states() == ["accepted"] * 3


def test_eta_is_down(eta, receipts):
    eta.shutdown()
    eta.server_close()
    assert send(eta) == {"failed_devices": 1}
    assert states() == ["pending"] * 3


def test_device_without_credentials(eta, receipts):
    assert send(eta, "POS-2") == {"failed_devices": 1}
    assert eta.logins == []


@pytest.mark.parametrize("limit", ["MAX_RECEIPTS", "MAX_BYTES"])
def test_batches(eta, receipts, monkeypatch, limit):
    monkeypatch.setattr(sender, limit, 2 if limit == "MAX_RECEIPTS" else 10)
    send(eta)
    sizes = [len(batch) for batch in eta.batches]
    assert sizes == ([2, 1] if limit == "MAX_RECEIPTS" else [1, 1, 1])
    assert states() == ["submitted"] * 3


@requires_postgres
def test_command(eta, receipts, monkeypatch, tmp_path):
    keys = tmp_path / "eta.json"
    keys.write_text(json.dumps({"POS-1": {"client_id": "id", "client_secret": "secret"}}))
    settings = Settings(
        environment="test", eta_environment="preprod", eta_credentials_file=str(keys),
        seller_rin="1", seller_name="S", seller_activity_code="1",
    )
    monkeypatch.setattr(send_receipts, "get_settings", lambda: settings)
    monkeypatch.setattr(send_receipts, "EtaClient", lambda *_: EtaClient(eta.url, eta.url))
    send_receipts.main()
    assert states() == ["submitted"] * 3
    eta.shutdown()
    eta.server_close()
    with pytest.raises(SystemExit):
        send_receipts.main()


def test_command_is_off_by_default(monkeypatch):
    monkeypatch.setattr(send_receipts, "get_settings", lambda: Settings(environment="test"))
    with pytest.raises(SystemExit, match="off"):
        send_receipts.main()
