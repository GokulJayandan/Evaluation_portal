"""Safety tests for the test-only synthetic account seeder."""

import pytest

from app.seed_performance import TEST_CONFIRMATION, validate_environment


def test_seed_requires_test_environment():
    with pytest.raises(SystemExit, match="APP_ENVIRONMENT=test"):
        validate_environment("postgresql+asyncpg://user:pass@localhost/hackathon_test", "development", TEST_CONFIRMATION)


def test_seed_requires_explicit_confirmation():
    with pytest.raises(SystemExit, match="PERF_SEED_CONFIRM"):
        validate_environment("postgresql+asyncpg://user:pass@localhost/hackathon_test", "test", "")


@pytest.mark.parametrize("database", ["hackathon", "production", "testdata"])
def test_seed_rejects_database_without_test_segment(database):
    with pytest.raises(SystemExit, match="database name"):
        validate_environment(f"postgresql+asyncpg://user:pass@localhost/{database}", "test", TEST_CONFIRMATION)


def test_seed_accepts_explicit_isolated_test_database():
    database_name = validate_environment(
        "postgresql+asyncpg://test_user:secret@127.0.0.1:5432/hackathon_test",
        "test",
        TEST_CONFIRMATION,
    )
    assert database_name == "hackathon_test"
