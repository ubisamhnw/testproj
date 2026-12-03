import socket

import pytest


def test_logged_in_client_is_authenticated(logged_in_client):
    response = logged_in_client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["username"] == "alice"


def test_logged_in_client_exposes_the_app(logged_in_client):
    assert logged_in_client.app.state.auth.users.get_by_username("alice") is not None


def test_make_app_uses_an_in_memory_database(make_app):
    app = make_app()

    assert app.state.settings.database_path == ":memory:"


def test_external_network_is_still_blocked():
    sock = socket.socket()
    try:
        with pytest.raises(Exception) as exc_info:
            sock.connect(("93.184.216.34", 80))
    finally:
        sock.close()

    assert "외부 네트워크" in str(exc_info.value)
