import socket

import pytest

from apiserver.llm.url_policy import BaseUrlPolicy, UrlRejectedError


def fake_resolver(mapping: dict[str, list[str]] | None = None):
    """이름 -> 주소 목록을 돌려주는 가짜 리졸버. 목록에 없는 이름은 해석 실패."""
    table = mapping or {}

    def resolve(host: str) -> list[str]:
        if host not in table:
            raise socket.gaierror(f"cannot resolve {host}")
        return table[host]

    return resolve


def policy(mapping=None, *, allowed_hosts=(), public_only=False) -> BaseUrlPolicy:
    return BaseUrlPolicy(
        allowed_hosts=list(allowed_hosts),
        restrict_to_public=public_only,
        resolver=fake_resolver(mapping),
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://api.example.com/v1",
        "http://10.1.2.3:11434/v1",
        "http://172.16.0.5/v1",
        "http://192.168.0.5:1234/v1",
        "http://localhost:11434/v1",
        "http://127.0.0.1:11434/v1",
        "http://[::1]:11434/v1",
    ],
)
def test_public_private_and_loopback_are_allowed_by_default(url):
    policy({"api.example.com": ["93.184.216.34"], "localhost": ["127.0.0.1"]}).check(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://169.254.169.254/latest/meta-data",
        "http://169.254.1.1/v1",
        "http://[fe80::1]/v1",
    ],
)
def test_link_local_is_always_rejected(url):
    with pytest.raises(UrlRejectedError):
        policy().check(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://0.0.0.0:8000/v1",
        "http://[::]/v1",
        "http://224.0.0.1/v1",
        "http://240.0.0.1/v1",
        "http://255.255.255.255/v1",
    ],
)
def test_unspecified_multicast_reserved_and_broadcast_are_rejected(url):
    with pytest.raises(UrlRejectedError):
        policy().check(url)


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "ftp://10.1.2.3/v1", "10.1.2.3:11434/v1", "http:///v1", "https://"],
)
def test_other_schemes_missing_scheme_or_host_are_rejected(url):
    with pytest.raises(UrlRejectedError):
        policy().check(url)


def test_ipv4_mapped_ipv6_is_judged_as_ipv4():
    with pytest.raises(UrlRejectedError):
        policy().check("http://[::ffff:169.254.169.254]/v1")

    policy().check("http://[::ffff:10.1.2.3]/v1")


def test_name_resolving_to_link_local_is_rejected():
    with pytest.raises(UrlRejectedError):
        policy({"evil.example": ["169.254.169.254"]}).check("http://evil.example/v1")


def test_any_rejected_address_among_several_rejects_the_name():
    resolver = {"mixed.example": ["10.1.2.3", "169.254.169.254"]}

    with pytest.raises(UrlRejectedError):
        policy(resolver).check("http://mixed.example/v1")


def test_unresolvable_name_is_rejected():
    with pytest.raises(UrlRejectedError):
        policy().check("http://no-such-host.example/v1")


def test_allowed_hosts_limit_to_listed_hosts_ignoring_case_and_port():
    table = {"llm.corp": ["10.1.2.3"], "other.corp": ["10.1.2.4"]}
    strict = policy(table, allowed_hosts=["llm.corp"])

    strict.check("http://llm.corp:11434/v1")
    strict.check("http://LLM.Corp/v1")
    with pytest.raises(UrlRejectedError):
        strict.check("http://other.corp/v1")


def test_always_rejected_addresses_cannot_be_unlocked_by_allowed_hosts():
    allowed = policy(allowed_hosts=["169.254.169.254"])

    with pytest.raises(UrlRejectedError):
        allowed.check("http://169.254.169.254/latest/meta-data")


def test_allowed_host_name_resolving_to_link_local_is_still_rejected():
    allowed = policy({"llm.corp": ["169.254.169.254"]}, allowed_hosts=["llm.corp"])

    with pytest.raises(UrlRejectedError):
        allowed.check("http://llm.corp/v1")


@pytest.mark.parametrize(
    "url",
    ["http://10.1.2.3/v1", "http://192.168.0.5/v1", "http://127.0.0.1/v1", "http://localhost/v1"],
)
def test_public_only_rejects_private_and_loopback(url):
    with pytest.raises(UrlRejectedError):
        policy({"localhost": ["127.0.0.1"]}, public_only=True).check(url)


def test_public_only_allows_public_addresses():
    public = policy({"api.example.com": ["93.184.216.34"]}, public_only=True)

    public.check("https://api.example.com/v1")
    public.check("https://93.184.216.34/v1")


def test_rejection_message_does_not_repeat_the_full_url():
    url = "http://169.254.169.254/latest/meta-data/secret-path?token=abc123"

    with pytest.raises(UrlRejectedError) as exc_info:
        policy().check(url)

    message = str(exc_info.value)
    assert "secret-path" not in message
    assert "abc123" not in message
    assert url not in message
    assert "169.254.169.254" not in message


def test_default_resolver_uses_getaddrinfo(monkeypatch):
    calls = []

    def fake_getaddrinfo(host, port, *args, **kwargs):
        calls.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.9.8.7", 0))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)

    BaseUrlPolicy().check("http://inner.corp:8000/v1")

    assert calls == ["inner.corp"]
