"""`custom` provider 의 `base_url` 검증.

사내 서비스이므로 사설 주소와 localhost 는 기본 허용하고, 쓸 이유가 없는 위험한 주소
(링크 로컬, 미지정, 멀티캐스트, 예약, 브로드캐스트)와 http/https 이외의 스킴은 어떤 설정으로도
거부한다. 거부 메시지에는 입력한 주소를 되풀이하지 않는다.
"""

import ipaddress
import socket
from collections.abc import Callable, Sequence
from urllib.parse import urlsplit

Resolver = Callable[[str], Sequence[str]]


class UrlRejectedError(ValueError):
    """주소 정책에 맞지 않는다. 메시지에는 입력 주소를 담지 않는다."""


def default_resolver(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def _unmap(address: ipaddress.IPv4Address | ipaddress.IPv6Address):
    """IPv4-mapped IPv6(`::ffff:a.b.c.d`)는 IPv4 로 풀어 판정한다."""
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


_BROADCAST = ipaddress.IPv4Address("255.255.255.255")


def _is_always_rejected(address) -> bool:
    if address.is_loopback:
        # IPv6 `::1` 은 `::/8` 예약 대역에 속하지만 루프백은 허용 대상이다.
        return False
    return (
        address.is_link_local
        or address.is_unspecified
        or address.is_multicast
        or address.is_reserved
        or address == _BROADCAST
    )


def _is_internal(address) -> bool:
    return address.is_private or address.is_loopback


class BaseUrlPolicy:
    def __init__(
        self,
        allowed_hosts: Sequence[str] = (),
        restrict_to_public: bool = False,
        resolver: Resolver = default_resolver,
    ) -> None:
        self._allowed_hosts = tuple(host.strip().lower() for host in allowed_hosts if host.strip())
        self._restrict_to_public = restrict_to_public
        self._resolver = resolver

    def check(self, url: str) -> None:
        """허용되면 그대로 돌아오고, 아니면 `UrlRejectedError` 를 던진다."""
        host = self._parse_host(url)

        if self._allowed_hosts and host not in self._allowed_hosts:
            raise UrlRejectedError("허용된 호스트 목록에 없는 주소입니다.")

        for address in self._addresses(host):
            if _is_always_rejected(address):
                raise UrlRejectedError("사용할 수 없는 종류의 주소입니다.")
            if self._restrict_to_public and _is_internal(address):
                raise UrlRejectedError("공인 주소만 사용할 수 있습니다.")

    @staticmethod
    def _parse_host(url: str) -> str:
        try:
            parts = urlsplit(url.strip())
            host = parts.hostname
            parts.port  # 포트 형식 검증
        except ValueError:
            raise UrlRejectedError("주소 형식이 올바르지 않습니다.") from None
        if parts.scheme.lower() not in ("http", "https"):
            raise UrlRejectedError("주소는 http 또는 https 로 시작해야 합니다.")
        if not host:
            raise UrlRejectedError("주소에 호스트가 없습니다.")
        return host.lower()

    def _addresses(self, host: str) -> list:
        try:
            return [_unmap(ipaddress.ip_address(host))]
        except ValueError:
            pass  # IP 리터럴이 아니면 이름으로 해석한다.

        try:
            resolved = list(self._resolver(host))
        except OSError:
            raise UrlRejectedError("주소의 호스트를 찾을 수 없습니다.") from None
        if not resolved:
            raise UrlRejectedError("주소의 호스트를 찾을 수 없습니다.")

        addresses = []
        for raw in resolved:
            try:
                # 스코프 id(`fe80::1%eth0`)는 판정 전에 떼어 낸다.
                addresses.append(_unmap(ipaddress.ip_address(str(raw).split("%", 1)[0])))
            except ValueError:
                raise UrlRejectedError("주소의 호스트를 해석할 수 없습니다.") from None
        return addresses
