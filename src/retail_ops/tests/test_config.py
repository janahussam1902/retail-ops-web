import pytest

from retail_ops.core.config import PLACEHOLDER_SECRET, Settings


def test_default_secret_in_production():
    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret=PLACEHOLDER_SECRET)


def test_short_secret_in_production():
    with pytest.raises(ValueError):
        Settings(environment="production", jwt_secret="not-long-enough")


def test_valid_secret_in_production():
    settings = Settings(environment="production", jwt_secret="k" * 32)
    assert settings.jwt_secret == "k" * 32


def test_local_runs_without_a_secret():
    assert Settings(environment="local").environment == "local"
