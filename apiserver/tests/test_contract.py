import json

import pytest
from conftest import TEST_MASTER_KEY

from apiserver.contract import CONTRACT_PATH, EXPORT_COMMAND, build_contract_app, render_openapi
from apiserver.core.config import Settings
from apiserver.main import create_app

HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


def _operations(schema: dict):
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if method in HTTP_METHODS:
                yield path, method, operation


def test_operation_ids_are_explicit_and_unique():
    schema = build_contract_app().openapi()

    operation_ids = []
    for path, method, operation in _operations(schema):
        assert "operationId" in operation, f"{method.upper()} {path} has no operationId"
        operation_ids.append(operation["operationId"])

    assert len(operation_ids) == len(set(operation_ids)), "duplicate operationId found"


def test_health_operation_id():
    schema = build_contract_app().openapi()

    assert schema["paths"]["/api/v1/health"]["get"]["operationId"] == "get_health"


def test_chat_stream_is_recorded_as_event_stream_with_request_schema():
    schema = build_contract_app().openapi()

    operation = schema["paths"]["/api/v1/chat/stream"]["post"]
    assert operation["operationId"] == "chat_stream"
    assert "text/event-stream" in operation["responses"]["200"]["content"]

    request_schema_ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    request_schema = schema["components"]["schemas"][request_schema_ref.rsplit("/", 1)[-1]]
    assert {"question", "conversation_id"} <= set(request_schema["properties"])


def test_contract_does_not_depend_on_environment(monkeypatch):
    baseline = render_openapi(build_contract_app())

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "sk-should-never-appear")
    monkeypatch.setenv("LLM_MODEL", "some-other-model")

    polluted = render_openapi(build_contract_app())

    assert polluted == baseline
    assert b"sk-should-never-appear" not in polluted


def test_contract_app_ignores_env_when_settings_are_explicit(monkeypatch):
    # create_app(settings=...) 는 환경변수를 읽지 않는다.
    monkeypatch.setenv("LLM_PROVIDER", "unknown-provider")

    app = create_app(
        settings=Settings(
            _env_file=None,
            llm_provider="fake",
            settings_encryption_key=TEST_MASTER_KEY,
            database_path=":memory:",
        ),
        bootstrap_admin=False,
    )

    assert app.state.settings.llm_provider == "fake"


def test_contract_path_is_in_contracts_directory():
    assert CONTRACT_PATH.parent.name == "contracts"
    assert CONTRACT_PATH.name == "openapi.json"


def test_contract_file_matches_app():
    if not CONTRACT_PATH.exists():
        pytest.fail(
            f"계약 파일이 없습니다: {CONTRACT_PATH}\n"
            f"다음 명령으로 생성하세요: {EXPORT_COMMAND}"
        )

    expected = render_openapi(build_contract_app())
    actual = CONTRACT_PATH.read_bytes()

    assert actual == expected, (
        "contracts/openapi.json 이 현재 코드의 OpenAPI 스펙과 다릅니다.\n"
        f"다음 명령으로 갱신하고 diff를 검토한 뒤 함께 커밋하세요: {EXPORT_COMMAND}"
    )


def test_contract_is_lf_only_json_with_trailing_newline():
    if not CONTRACT_PATH.exists():
        pytest.fail(
            f"계약 파일이 없습니다: {CONTRACT_PATH}\n"
            f"다음 명령으로 생성하세요: {EXPORT_COMMAND}"
        )

    raw = CONTRACT_PATH.read_bytes()

    assert b"\r" not in raw, "계약 파일에 CR 문자가 있습니다 (LF만 허용)"
    assert raw.endswith(b"\n") and not raw.endswith(b"\n\n"), "끝에 개행이 정확히 1개여야 합니다"

    document = json.loads(raw.decode("utf-8"))
    assert document["openapi"].startswith("3.")


# --- 인증 요구사항의 계약 기록 -------------------------------------------------------

PUBLIC_OPERATIONS = {("get", "/api/v1/health"), ("post", "/api/v1/auth/login")}


def _operation_security(schema: dict, operation: dict):
    """operation 의 security. 없으면 문서 전체 기본값을 따른다."""
    return operation.get("security", schema.get("security"))


def test_session_cookie_security_scheme_is_declared():
    schema = build_contract_app().openapi()

    schemes = schema["components"]["securitySchemes"]
    cookie_schemes = [s for s in schemes.values() if s.get("type") == "apiKey" and s.get("in") == "cookie"]
    assert cookie_schemes, "세션 쿠키 인증 방식이 securitySchemes 에 없습니다"
    assert cookie_schemes[0]["name"] == "session"


def test_chat_stream_requires_authentication_and_documents_401():
    schema = build_contract_app().openapi()

    operation = schema["paths"]["/api/v1/chat/stream"]["post"]
    assert _operation_security(schema, operation)
    assert "401" in operation["responses"]


def test_every_admin_operation_requires_authentication_and_documents_401_and_403():
    schema = build_contract_app().openapi()

    admin_operations = [
        (path, method, operation)
        for path, method, operation in _operations(schema)
        if path.startswith("/api/v1/admin/")
    ]
    assert len(admin_operations) == 4
    for path, method, operation in admin_operations:
        assert _operation_security(schema, operation), f"{method.upper()} {path} 에 인증 요구가 없습니다"
        assert "401" in operation["responses"], f"{method.upper()} {path} 에 401 이 없습니다"
        assert "403" in operation["responses"], f"{method.upper()} {path} 에 403 이 없습니다"


def test_health_and_login_do_not_require_authentication():
    schema = build_contract_app().openapi()

    for method, path in PUBLIC_OPERATIONS:
        operation = schema["paths"][path][method]
        assert not _operation_security(schema, operation), f"{method.upper()} {path} 는 인증이 없어야 합니다"


def test_every_other_operation_requires_authentication():
    schema = build_contract_app().openapi()

    for path, method, operation in _operations(schema):
        if (method, path) in PUBLIC_OPERATIONS:
            continue
        assert _operation_security(schema, operation), f"{method.upper()} {path} 에 인증 요구가 없습니다"


def test_auth_and_admin_operation_ids_are_explicit_and_unique():
    schema = build_contract_app().openapi()

    ids = {}
    for path, method, operation in _operations(schema):
        if path.startswith(("/api/v1/auth/", "/api/v1/admin/")):
            ids[(method, path)] = operation.get("operationId")

    assert all(ids.values()), f"operationId 가 없는 operation: {ids}"
    assert len(set(ids.values())) == len(ids)
    assert set(ids.values()) == {
        "login",
        "logout",
        "get_me",
        "change_password",
        "list_users",
        "create_user",
        "set_user_active",
        "reset_user_password",
    }


def test_request_bodies_are_declared_for_auth_and_admin_posts():
    schema = build_contract_app().openapi()

    for path, method, operation in _operations(schema):
        if method != "post" or not path.startswith(("/api/v1/auth/", "/api/v1/admin/")):
            continue
        if path.endswith("/logout"):
            continue
        assert "requestBody" in operation, f"{method.upper()} {path} 에 요청 본문 스키마가 없습니다"


def test_contract_contains_no_secret_values():
    text = render_openapi(build_contract_app()).decode("utf-8")

    for forbidden in ("initial-admin-pw", "correct-password", "sk-", "$argon2"):
        assert forbidden not in text
    assert '"example"' not in text and '"examples"' not in text


def test_password_fields_are_write_only_secret_strings():
    schema = build_contract_app().openapi()

    login_body = schema["components"]["schemas"]["LoginRequest"]["properties"]["password"]
    assert login_body.get("writeOnly") is True
    assert "default" not in login_body


# --- LLM 설정 API의 계약 ---------------------------------------------------------

LLM_OPERATIONS = {
    ("get", "/api/v1/llm/providers"): "list_llm_providers",
    ("get", "/api/v1/llm/settings"): "get_llm_settings",
    ("put", "/api/v1/llm/settings"): "save_llm_settings",
    ("delete", "/api/v1/llm/settings"): "delete_llm_settings",
    ("post", "/api/v1/llm/models"): "list_llm_models",
}


def _schema_of(schema: dict, operation: dict) -> dict:
    ref = operation["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    return schema["components"]["schemas"][ref.rsplit("/", 1)[-1]]


def test_llm_operations_have_explicit_unique_ids_cookie_auth_and_401():
    schema = build_contract_app().openapi()

    found = {
        (method, path): operation
        for path, method, operation in _operations(schema)
        if path.startswith("/api/v1/llm/")
    }
    assert {key: op.get("operationId") for key, op in found.items()} == LLM_OPERATIONS
    all_ids = [op["operationId"] for _, _, op in _operations(schema)]
    assert len(all_ids) == len(set(all_ids))
    for (method, path), operation in found.items():
        assert _operation_security(schema, operation), f"{method.upper()} {path} 에 인증 요구가 없습니다"
        assert "401" in operation["responses"], f"{method.upper()} {path} 에 401 이 없습니다"


def test_api_key_request_fields_are_write_only_without_default_or_example():
    schema = build_contract_app().openapi()

    for request_name in ("SaveSettingsRequest", "ListModelsRequest"):
        field = schema["components"]["schemas"][request_name]["properties"]["api_key"]
        text = json.dumps(field)
        assert field.get("writeOnly") is True, request_name
        assert "default" not in text.replace('"default": null', ""), request_name
        assert "example" not in text, request_name


def test_settings_response_has_no_field_that_carries_the_key_value():
    schema = build_contract_app().openapi()

    properties = set(schema["components"]["schemas"]["SettingsResponse"]["properties"])

    assert {"api_key_set", "api_key_masked"} <= properties
    assert "api_key" not in properties
    assert not {p for p in properties if "encrypted" in p or "enc" == p or "secret" in p}


def test_chat_stream_documents_409_for_unusable_llm_settings():
    schema = build_contract_app().openapi()

    assert "409" in schema["paths"]["/api/v1/chat/stream"]["post"]["responses"]


def test_contract_does_not_change_with_llm_settings_environment_variables(monkeypatch):
    baseline = render_openapi(build_contract_app())

    monkeypatch.setenv("LLM_PROVIDER", "custom")
    monkeypatch.setenv("LLM_BASE_URL", "http://10.1.2.3:11434/v1")
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY", "env-master-key-must-not-leak")
    monkeypatch.setenv("LLM_API_KEY", "sk-env-user-key-must-not-leak")
    monkeypatch.setenv("LLM_ALLOWED_BASE_URL_HOSTS", "llm.corp")
    monkeypatch.setenv("LLM_REQUEST_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("LLM_RESTRICT_BASE_URL_TO_PUBLIC", "true")

    polluted = render_openapi(build_contract_app())

    assert polluted == baseline
    for leaked in (b"env-master-key", b"sk-env-user-key", b"10.1.2.3", b"llm.corp"):
        assert leaked not in polluted


def test_contract_contains_no_master_key_or_user_key_values():
    text = render_openapi(build_contract_app()).decode("utf-8")

    assert TEST_MASTER_KEY not in text
    assert "ZHVtbXktY29udHJhY3Qta2V5" not in text
    assert "SETTINGS_ENCRYPTION_KEY" not in text


def test_contract_does_not_change_with_admin_environment_variables(monkeypatch):
    baseline = render_openapi(build_contract_app())

    monkeypatch.setenv("ADMIN_USERNAME", "someone")
    monkeypatch.setenv("ADMIN_PASSWORD", "env-admin-password")
    monkeypatch.setenv("DATABASE_PATH", "Z:/should/not/be/created.db")
    monkeypatch.setenv("SESSION_COOKIE_NAME", "other-cookie")

    polluted = render_openapi(build_contract_app())

    assert polluted == baseline
    assert b"env-admin-password" not in polluted
    assert b"other-cookie" not in polluted


def test_building_the_contract_does_not_create_a_database_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "must-not-exist.db"))

    build_contract_app()

    assert not (tmp_path / "must-not-exist.db").exists()
