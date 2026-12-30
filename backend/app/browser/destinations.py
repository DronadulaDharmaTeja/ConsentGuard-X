"""Exact, operator-configured HTTPS endpoints with owner-specific host rules."""
import ipaddress
import re
import socket
from urllib.parse import urlsplit

from sqlalchemy import select

from ..models import websites


class Blocked(Exception):
    pass


def parse(url):
    if not re.fullmatch(r"https://[a-z0-9.-]{3,253}/[a-zA-Z0-9_./-]*", url):
        raise Blocked("invalid_url")
    parts = urlsplit(url)
    labels = parts.netloc.split(".")
    if (len(labels) < 2 or not re.fullmatch("[a-z]{2,63}", labels[-1])
            or any(not re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x)
                   or x.startswith("xn--") for x in labels)
            or labels[-1] in {"local", "internal", "localhost", "lan", "home"}
            or "//" in parts.path or set(parts.path.split("/")) & {".", ".."}):
        raise Blocked("invalid_url")
    return parts


def resolve(host):
    try:
        answers = socket.getaddrinfo(host + ".", 443, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(item[4][0]) for item in answers]
    except (OSError, ValueError):
        raise Blocked("dns_unavailable") from None
    for ip in ips:
        if (str(ip) == "168.63.129.16" or not ip.is_global or ip.is_reserved or ip.is_multicast or ip.is_loopback
                or ip.is_link_local or ip.is_unspecified or ip.is_private
                or (ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo
                    or ip.scope_id or ip not in ipaddress.ip_network("2000::/3")))):
            raise Blocked("unsafe_address")
    if not ips:
        raise Blocked("dns_unavailable")
    return str(ips[0])


def validate(db, owner, url, endpoints):
    parts = parse(url)
    if url not in endpoints:
        raise Blocked("endpoint_not_enabled")
    rule = db.execute(select(websites).where(websites.c.owner_id == owner,
        websites.c.host == parts.hostname).with_for_update(read=True)).first()
    if not rule or rule.rule != "allow":
        raise Blocked("host_not_allowed")
    return str(rule.id), resolve(parts.hostname)

