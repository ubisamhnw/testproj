"""모든 라우트를 순회해, 의도적으로 공개한 두 개 외에는 로그인 없이 401 인지 확인한다.

새 엔드포인트를 만들고 인증을 붙이는 것을 잊으면 이 테스트가 실패한다(기본이 거부).
"""

import re

from fastapi.testclient import TestClient

PUBLIC = {
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/auth/login"),
}

HTTP_METHODS = {"get", "put", "post", "delete", "patch"}


def api_operations(app):
    """공개 API 인 OpenAPI 스펙에서 (메서드, 경로)를 얻는다. 라우터 내부 구조에 기대지 않는다.

    FastAPI 의 문서 경로(/docs 등)는 스펙에 없으므로 자연히 대상에서 빠진다.
    """
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method in HTTP_METHODS:
                yield method.upper(), path


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def test_there_are_operations_to_check(make_app):
    operations = list(api_operations(make_app()))

    assert len(operations) >= 10
    assert PUBLIC <= set(operations)


def test_every_route_except_the_public_ones_requires_a_login(make_app):
    app = make_app()
    unprotected = []

    with TestClient(app) as client:
        for method, path in api_operations(app):
            if (method, path) in PUBLIC:
                continue
            response = client.request(method, concrete(path), json={})
            if response.status_code != 401:
                unprotected.append((method, path, response.status_code))

    assert not unprotected, f"로그인 없이 401 이 아닌 라우트: {unprotected}"


def test_public_routes_do_not_require_a_login(make_app):
    app = make_app()
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        # 로그인은 자격 증명이 틀리면 401 이지만, 인증 의존성 때문에 막히는 것이 아니라 검증 결과다.
        response = client.post("/api/v1/auth/login", json={"username": "x", "password": "y"})
        assert response.status_code == 401
        assert response.json()["detail"]["code"] == "invalid_credentials"


def test_an_unprotected_route_would_be_caught(make_app):
    """보호 장치가 실제로 일을 하는지: 인증 없는 라우트를 일부러 추가하면 검사가 잡아내야 한다."""
    app = make_app()

    @app.get("/api/v1/oops-no-auth")
    def oops():
        return {"leak": True}

    app.openapi_schema = None  # 라우트를 추가했으니 스펙을 다시 만든다.
    unprotected = []
    with TestClient(app) as client:
        for method, path in api_operations(app):
            if (method, path) in PUBLIC:
                continue
            if client.request(method, concrete(path), json={}).status_code != 401:
                unprotected.append(path)

    assert unprotected == ["/api/v1/oops-no-auth"]
