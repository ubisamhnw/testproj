from pathlib import Path

import pytest
from pydantic import ValidationError

from apiserver.core.config import Settings

LLM_ENV_VARS = ("LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL")
AUTH_ENV_VARS = (
    "ADMIN_USERNAME",
    "ADMIN_PASSWORD",
    "DATABASE_PATH",
    "SESSION_IDLE_MINUTES",
    "SESSION_COOKIE_NAME",
    "SESSION_COOKIE_SECURE",
    "LOGIN_MAX_ATTEMPTS",
    "LOGIN_LOCK_MINUTES",
    "ALLOWED_ORIGINS",
)
LLM_SETTINGS_ENV_VARS = (
    "SETTINGS_ENCRYPTION_KEY",
    "LLM_REQUEST_TIMEOUT_SECONDS",
    "LLM_MODELS_TIMEOUT_SECONDS",
    "LLM_ALLOWED_BASE_URL_HOSTS",
    "LLM_RESTRICT_BASE_URL_TO_PUBLIC",
)
APISERVER_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def clean_llm_env(monkeypatch):
    for name in (*LLM_ENV_VARS, *AUTH_ENV_VARS, *LLM_SETTINGS_ENV_VARS):
        monkeypatch.delenv(name, raising=False)


def make(**kwargs) -> Settings:
    # 실제 .env 파일이 테스트에 영향을 주지 않도록 기본은 env_file 없이 만든다.
    kwargs.setdefault("_env_file", None)
    return Settings(**kwargs)


def test_defaults_to_fake_provider():
    settings = make()

    assert settings.llm_provider == "fake"
    assert settings.llm_api_key is None


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "unknown")

    with pytest.raises(ValidationError) as exc_info:
        make()

    message = str(exc_info.value)
    assert "LLM_PROVIDER" in message
    assert "fake" in message and "openai" in message


def test_openai_requires_api_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")

    with pytest.raises(ValidationError) as exc_info:
        make()

    assert "LLM_API_KEY" in str(exc_info.value)


def test_openai_with_blank_api_key_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "   ")

    with pytest.raises(ValidationError) as exc_info:
        make()

    assert "LLM_API_KEY" in str(exc_info.value)


def test_openai_with_api_key_is_accepted(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-secret")
    monkeypatch.setenv("LLM_MODEL", "gpt-test")

    settings = make()

    assert settings.llm_provider == "openai"
    assert settings.llm_model == "gpt-test"
    assert settings.llm_base_url is None
    assert settings.llm_api_key.get_secret_value() == "sk-test-secret"


def test_custom_provider_reads_base_url_without_api_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "custom")
    monkeypatch.setenv("LLM_BASE_URL", "http://localhost:9999/v1")

    settings = make()

    assert settings.llm_provider == "custom"
    assert settings.llm_base_url == "http://localhost:9999/v1"


def test_environment_variable_overrides_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=from-file\nLLM_PROVIDER=fake\n", encoding="utf-8")
    monkeypatch.setenv("LLM_MODEL", "from-env")

    settings = Settings(_env_file=env_file)

    assert settings.llm_model == "from-env"


def test_env_file_is_read_when_no_environment_variable(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=from-file\n", encoding="utf-8")

    settings = Settings(_env_file=env_file)

    assert settings.llm_model == "from-file"


def test_secret_is_hidden_in_repr_and_str(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "sk-super-secret-value")

    settings = make()

    assert "sk-super-secret-value" not in repr(settings)
    assert "sk-super-secret-value" not in str(settings)
    assert "sk-super-secret-value" not in settings.model_dump_json()


def test_env_example_has_all_settings_and_empty_key():
    text = (APISERVER_DIR / ".env.example").read_text(encoding="utf-8")
    lines = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }

    for name in LLM_ENV_VARS:
        assert name in lines, f".env.example 에 {name} 항목이 없습니다"
    assert lines["LLM_API_KEY"] == ""


def test_env_file_is_gitignored():
    lines = (APISERVER_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert ".env" in [line.strip() for line in lines]


def test_auth_defaults():
    settings = make()

    assert settings.admin_username is None
    assert settings.admin_password is None
    assert settings.session_idle_minutes == 480
    assert settings.session_cookie_name == "session"
    assert settings.session_cookie_secure is False
    assert settings.login_max_attempts == 5
    assert settings.login_lock_minutes == 15
    assert settings.allowed_origins == ["http://localhost:5173"]
    assert settings.database_path.endswith("app.db")


def test_auth_settings_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "root")
    monkeypatch.setenv("ADMIN_PASSWORD", "correct-horse")
    monkeypatch.setenv("DATABASE_PATH", ":memory:")
    monkeypatch.setenv("SESSION_IDLE_MINUTES", "30")
    monkeypatch.setenv("SESSION_COOKIE_NAME", "sid")
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("LOGIN_LOCK_MINUTES", "1")
    monkeypatch.setenv("ALLOWED_ORIGINS", '["http://a.example","http://b.example"]')

    settings = make()

    assert settings.admin_username == "root"
    assert settings.admin_password.get_secret_value() == "correct-horse"
    assert settings.database_path == ":memory:"
    assert settings.session_idle_minutes == 30
    assert settings.session_cookie_name == "sid"
    assert settings.session_cookie_secure is True
    assert settings.login_max_attempts == 3
    assert settings.login_lock_minutes == 1
    assert settings.allowed_origins == ["http://a.example", "http://b.example"]


@pytest.mark.parametrize(
    "name",
    ["SESSION_IDLE_MINUTES", "LOGIN_MAX_ATTEMPTS", "LOGIN_LOCK_MINUTES"],
)
@pytest.mark.parametrize("value", ["0", "-1"])
def test_auth_numeric_settings_must_be_positive(monkeypatch, name, value):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as exc_info:
        make()

    assert name in str(exc_info.value).upper()


def test_blank_admin_values_are_treated_as_unset(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "   ")
    monkeypatch.setenv("ADMIN_PASSWORD", "")

    settings = make()

    assert settings.admin_username is None
    assert settings.admin_password is None


def test_blank_database_path_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", "  ")

    settings = make()

    assert settings.database_path.endswith("app.db")


def test_admin_password_is_hidden_in_repr_and_str(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "root")
    monkeypatch.setenv("ADMIN_PASSWORD", "super-secret-admin-pw")

    settings = make()

    assert "super-secret-admin-pw" not in repr(settings)
    assert "super-secret-admin-pw" not in str(settings)
    assert "super-secret-admin-pw" not in settings.model_dump_json()


def test_env_example_lists_auth_settings_with_empty_admin_password():
    text = (APISERVER_DIR / ".env.example").read_text(encoding="utf-8")
    lines = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }

    for name in ("ADMIN_USERNAME", "ADMIN_PASSWORD", "DATABASE_PATH"):
        assert name in lines, f".env.example 에 {name} 항목이 없습니다"
    assert lines["ADMIN_PASSWORD"] == ""


def test_llm_settings_defaults():
    settings = make()

    assert settings.settings_encryption_key is None
    assert settings.llm_request_timeout_seconds == 120
    assert settings.llm_models_timeout_seconds == 10
    assert settings.llm_allowed_base_url_hosts == []
    assert settings.llm_restrict_base_url_to_public is False


def test_llm_settings_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "master-key-value")
    monkeypatch.setenv("LLM_REQUEST_TIMEOUT_SECONDS", "30")
    monkeypatch.setenv("LLM_MODELS_TIMEOUT_SECONDS", "3")
    monkeypatch.setenv("LLM_ALLOWED_BASE_URL_HOSTS", "llm.corp")
    monkeypatch.setenv("LLM_RESTRICT_BASE_URL_TO_PUBLIC", "true")

    settings = make()

    assert settings.settings_encryption_key.get_secret_value() == "master-key-value"
    assert settings.llm_request_timeout_seconds == 30
    assert settings.llm_models_timeout_seconds == 3
    assert settings.llm_allowed_base_url_hosts == ["llm.corp"]
    assert settings.llm_restrict_base_url_to_public is True


@pytest.mark.parametrize(
    "name",
    ["LLM_REQUEST_TIMEOUT_SECONDS", "LLM_MODELS_TIMEOUT_SECONDS"],
)
@pytest.mark.parametrize("value", ["0", "-5"])
def test_llm_timeouts_must_be_positive(monkeypatch, name, value):
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError) as exc_info:
        make()

    assert name in str(exc_info.value).upper()


def test_allowed_base_url_hosts_are_split_trimmed_and_lowercased(monkeypatch):
    monkeypatch.setenv("LLM_ALLOWED_BASE_URL_HOSTS", " LLM.Corp , ,10.1.2.3,,Ollama.Local ")

    settings = make()

    assert settings.llm_allowed_base_url_hosts == ["llm.corp", "10.1.2.3", "ollama.local"]


def test_blank_allowed_base_url_hosts_is_empty_list(monkeypatch):
    monkeypatch.setenv("LLM_ALLOWED_BASE_URL_HOSTS", "  ")

    assert make().llm_allowed_base_url_hosts == []


def test_master_key_is_hidden_in_repr_str_and_json(monkeypatch):
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "super-secret-master-key")

    settings = make()

    assert "super-secret-master-key" not in repr(settings)
    assert "super-secret-master-key" not in str(settings)
    assert "super-secret-master-key" not in settings.model_dump_json()


def test_env_example_lists_llm_settings_with_empty_master_key():
    text = (APISERVER_DIR / ".env.example").read_text(encoding="utf-8")
    lines = {
        line.split("=", 1)[0].strip(): line.split("=", 1)[1].strip()
        for line in text.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }

    for name in LLM_SETTINGS_ENV_VARS:
        assert name in lines, f".env.example 에 {name} 항목이 없습니다"
    assert lines["SETTINGS_ENCRYPTION_KEY"] == ""
    for provider in ("fake", "openai", "openrouter", "custom"):
        assert provider in text


def test_data_directory_is_gitignored():
    lines = (APISERVER_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()

    assert "data/" in [line.strip() for line in lines]
