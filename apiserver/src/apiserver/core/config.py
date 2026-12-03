from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from apiserver.llm.registry import KeyRequirement, UrlRequirement, get_provider, provider_ids

# provider 목록은 레지스트리가 유일한 출처다.
SUPPORTED_PROVIDERS = provider_ids()

# apiserver/src/apiserver/core/config.py -> parents[3] == apiserver/, parents[4] == 저장소 루트
_APISERVER_DIR = Path(__file__).resolve().parents[3]
_REPO_ROOT = _APISERVER_DIR.parent


class Settings(BaseSettings):
    """환경변수(및 .env)에서 읽는 서버 설정. 실제 환경변수가 .env보다 우선한다."""

    model_config = SettingsConfigDict(
        # 뒤에 오는 파일이 앞 파일보다 우선하므로 루트 .env -> apiserver/.env 순서로 둔다.
        env_file=(_REPO_ROOT / ".env", _APISERVER_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: str = "fake"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None

    # 사용자 LLM 키 암호화용 Fernet 마스터 키. 형식 검증은 기동 시점(create_app)에 한다.
    settings_encryption_key: SecretStr | None = None
    llm_request_timeout_seconds: float = Field(default=120, gt=0)
    llm_models_timeout_seconds: float = Field(default=10, gt=0)
    # 쉼표로 구분한 호스트 목록. NoDecode: JSON 이 아니라 아래 validator 로 직접 나눈다.
    llm_allowed_base_url_hosts: Annotated[list[str], NoDecode] = []
    llm_restrict_base_url_to_public: bool = False

    # 첫 관리자 등록용. 관리자가 하나도 없을 때만 기동 시 한 번 쓰이고, 이후에는 무시된다.
    admin_username: str | None = None
    admin_password: SecretStr | None = None

    # ":memory:" 를 주면 메모리 DB를 쓴다(테스트, 계약 생성).
    database_path: str = str(_APISERVER_DIR / "data" / "app.db")

    session_idle_minutes: int = Field(default=480, gt=0)
    session_cookie_name: str = "session"
    session_cookie_secure: bool = False
    login_max_attempts: int = Field(default=5, gt=0)
    login_lock_minutes: int = Field(default=15, gt=0)
    allowed_origins: list[str] = ["http://localhost:5173"]

    # 테스트에서만 낮춘다. 프로덕션은 argon2 라이브러리 기본값을 쓴다(None).
    password_hash_time_cost: int | None = Field(default=None, gt=0)
    password_hash_memory_kib: int | None = Field(default=None, gt=0)

    @field_validator("llm_provider")
    @classmethod
    def _check_provider(cls, value: str) -> str:
        provider = value.strip().lower()
        if provider not in SUPPORTED_PROVIDERS:
            supported = ", ".join(SUPPORTED_PROVIDERS)
            raise ValueError(
                f"LLM_PROVIDER 값 '{value}' 은(는) 지원하지 않습니다. 지원하는 값: {supported}"
            )
        return provider

    @field_validator("settings_encryption_key", mode="before")
    @classmethod
    def _blank_encryption_key_is_none(cls, value: object) -> object:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        return value if raw.strip() else None

    @field_validator("llm_allowed_base_url_hosts", mode="before")
    @classmethod
    def _split_allowed_hosts(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, str):
            value = value.split(",")
        return [str(item).strip().lower() for item in value if str(item).strip()]

    @field_validator("llm_base_url")
    @classmethod
    def _blank_base_url_is_none(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return value.strip()

    @field_validator("database_path", mode="before")
    @classmethod
    def _blank_database_path_uses_default(cls, value: object) -> object:
        if value is None or not str(value).strip():
            return str(_APISERVER_DIR / "data" / "app.db")
        return str(value).strip()

    @field_validator("admin_username", mode="before")
    @classmethod
    def _blank_admin_username_is_none(cls, value: str | None) -> str | None:
        if value is None or not str(value).strip():
            return None
        return str(value).strip()

    @field_validator("admin_password", mode="before")
    @classmethod
    def _blank_admin_password_is_none(cls, value: object) -> object:
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        return value if raw else None

    @model_validator(mode="after")
    def _check_llm_provider_requirements(self) -> "Settings":
        spec = get_provider(self.llm_provider)
        key = self.llm_api_key.get_secret_value().strip() if self.llm_api_key else ""
        if spec.key == KeyRequirement.REQUIRED and not key:
            raise ValueError(f"LLM_PROVIDER={spec.id} 에는 LLM_API_KEY 가 필요합니다.")
        if spec.url == UrlRequirement.REQUIRED and not self.llm_base_url:
            raise ValueError(f"LLM_PROVIDER={spec.id} 에는 LLM_BASE_URL 이 필요합니다.")
        if spec.url == UrlRequirement.FIXED and self.llm_base_url:
            raise ValueError(
                f"LLM_PROVIDER={spec.id} 는 주소가 고정이라 LLM_BASE_URL 을 쓸 수 없습니다. "
                "사설 호환 서버(Ollama, LM Studio 등)는 LLM_PROVIDER=custom 을 사용하세요."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
