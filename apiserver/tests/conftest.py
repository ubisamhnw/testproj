import inspect
import socket

import pytest


@pytest.fixture
def anyio_backend():
    # anyio 기본값은 trio 까지 파라미터화하므로 asyncio 로 고정한다.
    return "asyncio"


LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


class NetworkBlockedError(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def block_network(monkeypatch, request):
    """기본 테스트는 외부 네트워크로 나가는 연결을 만들지 않는다.

    `socket.socket` 생성 자체를 막으면 asyncio 이벤트 루프가 내부에서 쓰는 소켓이 깨지고,
    Windows 의 ProactorEventLoop 는 self-pipe 를 루프백 `connect` 로 만든다. 그래서
    루프백(127.0.0.1, ::1, localhost)은 허용하고 그 외 주소로의 연결만 막는다.
    TestClient 같은 인프로세스 호출은 연결을 만들지 않아 영향이 없다.
    실제 외부 연결이 필요한 테스트는 `@pytest.mark.allow_network` 로 표시한다.
    """
    if request.node.get_closest_marker("allow_network"):
        return

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def _is_loopback(address) -> bool:
        host = address[0] if isinstance(address, tuple) and address else address
        return host in LOOPBACK_HOSTS

    def guarded_connect(self, address):
        if not _is_loopback(address):
            raise NetworkBlockedError(f"테스트에서 외부 네트워크 연결을 만들 수 없습니다: {address!r}")
        return real_connect(self, address)

    def guarded_connect_ex(self, address):
        if not _is_loopback(address):
            raise NetworkBlockedError(f"테스트에서 외부 네트워크 연결을 만들 수 없습니다: {address!r}")
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)


TEST_PASSWORD = "correct-password"
# 테스트 전용 고정 Fernet 마스터 키(32바이트 URL-safe base64). 실제 키가 아니다.
TEST_MASTER_KEY = "dGVzdC1tYXN0ZXIta2V5LWZvci11bml0LXRlc3RzISE="


def make_test_settings(**overrides):
    """테스트용 설정. 메모리 DB, fake LLM, 낮은 해시 비용, .env 무시."""
    from apiserver.core.config import Settings

    values = dict(
        _env_file=None,
        llm_provider="fake",
        settings_encryption_key=TEST_MASTER_KEY,
        database_path=":memory:",
        password_hash_time_cost=1,
        password_hash_memory_kib=32,
    )
    values.update(overrides)
    return Settings(**values)


def add_test_user(app, username, role="user", must_change=False, password=TEST_PASSWORD):
    """저장소에 직접 사용자를 만든다(관리자 API 를 거치지 않는다)."""
    container = app.state.auth
    return container.users.create(
        username,
        container.passwords.hash(password),
        role,
        must_change_password=must_change,
        now=1,
    )


@pytest.fixture
def make_app():
    """설정을 덮어쓸 수 있는 앱 생성기. 첫 관리자 등록은 건너뛴다."""
    from apiserver.main import create_app

    created = []

    def factory(**overrides):
        app = create_app(settings=make_test_settings(**overrides), bootstrap_admin=False)
        created.append(app)
        return app

    yield factory
    for app in created:
        app.state.auth.db.close()


@pytest.fixture
def add_user():
    """`add_user(app, "bob", role=..., must_change=...)` 형태로 쓰는 사용자 생성 헬퍼."""
    return add_test_user


@pytest.fixture
def logged_in_client(make_app):
    """`alice`(일반 사용자)로 로그인한 TestClient 를 돌려준다. 앱은 `client.app` 으로 접근한다."""
    from fastapi.testclient import TestClient

    app = make_app()
    add_test_user(app, "alice")
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login", json={"username": "alice", "password": TEST_PASSWORD}
        )
        assert response.status_code == 200
        yield client


def pytest_configure(config):
    config.addinivalue_line("markers", "allow_network: 이 테스트는 실제 소켓을 사용한다")


def pytest_collection_modifyitems(items):
    # `async def` 테스트에 anyio 마커를 자동으로 붙여 별도 플러그인 없이 실행한다.
    for item in items:
        if inspect.iscoroutinefunction(getattr(item, "function", None)):
            item.add_marker(pytest.mark.anyio)
