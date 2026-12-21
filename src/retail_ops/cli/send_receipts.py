"""Send waiting e-receipts to ETA. Run it every few minutes."""
import json
import logging
import pathlib

import httpx
from sqlalchemy import text

from ..core.config import get_settings
from ..core.db import get_engine, session_scope
from ..core.logging import configure_logging
from ..fiscal.eta import HOSTS, Credentials, EtaClient
from ..fiscal.sender import ReceiptSender

logger = logging.getLogger("retail_ops.eta")

LOCK_KEY = 7_203_114


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.eta_environment == "off":
        raise SystemExit("RETAIL_OPS_ETA_ENVIRONMENT is off")
    raw = json.loads(pathlib.Path(settings.eta_credentials_file).read_text(encoding="utf-8"))
    credentials = {serial: Credentials(**values) for serial, values in raw.items()}
    identity, api = HOSTS[settings.eta_environment]
    client = EtaClient(
        httpx.URL(scheme="https", host=identity), httpx.URL(scheme="https", host=api)
    )

    with get_engine().connect() as connection:
        # held until the connection closes, so two runs do not send the same receipts
        if not connection.scalar(text("select pg_try_advisory_lock(:key)"), {"key": LOCK_KEY}):
            logger.warning("eta_already_running")
            return
        try:
            with session_scope() as session:
                counts = ReceiptSender(session, client, credentials).run()
        finally:
            connection.execute(text("select pg_advisory_unlock(:key)"), {"key": LOCK_KEY})
    logger.info("eta_run_finished", extra={"counts": dict(counts)})
    if counts["failed_devices"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
