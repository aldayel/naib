from pathlib import Path

import pytest
from pydantic import ValidationError

from naib.settings import Settings


@pytest.mark.unit
def test_defaults_match_the_harness_rules() -> None:
    settings = Settings()

    assert settings.tool_call_budget == 12
    assert settings.token_budget > 0
    assert settings.llm_temperature == 0.0


@pytest.mark.unit
def test_environment_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DB_URL", "postgresql+psycopg://other:other@db:5432/other")
    monkeypatch.setenv("TOOL_CALL_BUDGET", "8")

    settings = Settings()

    assert settings.db_url == "postgresql+psycopg://other:other@db:5432/other"
    assert settings.tool_call_budget == 8


@pytest.mark.unit
def test_tool_call_budget_cannot_exceed_twelve() -> None:
    with pytest.raises(ValidationError):
        Settings(tool_call_budget=13)


@pytest.mark.unit
def test_tool_call_budget_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        Settings(tool_call_budget=0)


@pytest.mark.unit
def test_temperature_must_be_within_model_range() -> None:
    with pytest.raises(ValidationError):
        Settings(llm_temperature=2.5)


@pytest.mark.unit
def test_env_file_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text("LLM_MODEL=test-model\nTOKEN_BUDGET=1234\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    settings = Settings()

    assert settings.llm_model == "test-model"
    assert settings.token_budget == 1234
