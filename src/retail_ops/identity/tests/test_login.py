from datetime import timedelta

import pytest

from conftest import ADMIN, OPERATOR
from retail_ops.core.db import session_scope
from retail_ops.identity import service
from retail_ops.identity.models import LoginAttempt, User, utcnow
from retail_ops.identity.service import MAX_FAILURES_PER_EMAIL, MAX_FAILURES_PER_IP


@pytest.fixture(autouse=True)
def cheap_hash(monkeypatch):
    calls = []

    def verify(password, encoded):
        calls.append(encoded)
        return password == ADMIN[1]

    monkeypatch.setattr(service, "verify_password", verify)
    return calls


def login(client, email=ADMIN[0], password="wrong-password"):
    return client.post("/api/v1/auth/token", data={"username": email, "password": password})


def test_guessing_is_stopped(client):
    for _ in range(MAX_FAILURES_PER_EMAIL):
        assert login(client).status_code == 401
    assert login(client).status_code == 429
    assert login(client, password=ADMIN[1]).status_code == 429
    assert login(client, OPERATOR[0]).status_code == 401


def test_guessing_many_emails_is_stopped(client):
    for number in range(MAX_FAILURES_PER_IP):
        assert login(client, f"user{number}@example.com").status_code == 401
    assert login(client, ADMIN[0], ADMIN[1]).status_code == 429


def test_login_clears_failures(client):
    for _ in range(3):
        for _ in range(MAX_FAILURES_PER_EMAIL - 1):
            login(client)
        assert login(client, password=ADMIN[1]).status_code == 200


def test_failures_expire(client):
    for _ in range(MAX_FAILURES_PER_EMAIL + 1):
        login(client)
    with session_scope() as session:
        for attempt in session.query(LoginAttempt):
            attempt.created_at = utcnow() - timedelta(minutes=16)
    assert login(client, password=ADMIN[1]).status_code == 200
    with session_scope() as session:
        assert session.query(LoginAttempt).count() == 0


def test_unknown_email_is_hashed_too(client, cheap_hash):
    login(client, "nobody@example.com")
    assert cheap_hash == [service.UNKNOWN_USER_HASH]


def test_inactive_account_cannot_log_in(client):
    with session_scope() as session:
        session.query(User).filter_by(email=ADMIN[0]).one().is_active = False
    assert login(client, password=ADMIN[1]).status_code == 401


def test_padded_email_shares_the_limit(client):
    for number in range(MAX_FAILURES_PER_EMAIL):
        assert login(client, ADMIN[0] + " " * (320 + number) + "x").status_code == 401
    assert login(client, password=ADMIN[1]).status_code == 429


@pytest.mark.parametrize(
    "address, network",
    [
        ("2001:db8:1:2:3::4", "2001:db8:1:2::/64"),
        ("::ffff:192.0.2.1", "192.0.2.1"),
        ("192.0.2.1", "192.0.2.1"),
        ("testclient", "testclient"),
    ],
)
def test_ipv6_is_counted_by_network(address, network):
    assert service._network(address) == network
