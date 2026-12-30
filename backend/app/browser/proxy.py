"""Single-hop HTTPS broker. Never pass browser cookies or environment proxies."""
from http.client import HTTPSConnection
import socket
import ssl
from urllib.parse import urljoin

from .destinations import Blocked, parse, validate
from .worker import render_html
from ..privacy.analyzer import inspect
from ..privacy.redaction import render


class PinnedHTTPS(HTTPSConnection):
    def __init__(self, host, ip):
        super().__init__(host, 443, timeout=5, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        family = socket.AF_INET6 if ":" in self.ip else socket.AF_INET
        raw = socket.socket(family, socket.SOCK_STREAM)
        try:
            raw.settimeout(5)
            raw.connect((self.ip, 443))
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def exchange(parts, ip, prepared):
    conn = PinnedHTTPS(parts.hostname, ip)
    try:
        headers = {"Connection": "close", "Accept-Encoding": "identity",
                   "Accept": "text/html, text/plain, application/json"}
        if prepared.mime:
            headers["Content-Type"] = prepared.mime
        conn.request(prepared.method, parts.path, body=prepared.body or None, headers=headers)
        response = conn.getresponse()
        if 300 <= response.status < 400:
            return response.status, response.getheader("Location"), "", b""
        if not 200 <= response.status < 300:
            raise Blocked("upstream_status")
        if response.status == 204:
            return 204, None, "text/plain", b""
        if response.getheader("Content-Disposition") is not None or response.getheader(
                "Content-Encoding", "identity").lower() != "identity":
            raise Blocked("download")
        mime = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        if mime not in {"text/html", "text/plain", "application/json"}:
            raise Blocked("download")
        return response.status, None, mime, response.read(12001)
    finally:
        conn.close()


def dispatch(db, owner, url, ip, endpoints, prepared, prefs):
    parts = parse(url)
    # Use only the address checked in the final authorization transaction.
    status, location, mime, raw = exchange(parts, ip, prepared)
    if 300 <= status < 400:
        if not location or len(location) > 256:
            raise Blocked("invalid_redirect")
        validate(db, owner, urljoin(url, location), endpoints)
        raise Blocked("redirect_requires_new_consent")
    if len(raw) > 12000:
        raise Blocked("response_limit")
    text = raw.decode("utf-8", errors="strict")
    if mime == "text/html":
        text = render_html(text)
    if len(text) > 12000:
        raise Blocked("response_limit")
    if not text.strip():
        return {"status": status, "untrusted_text": ""}
    report = inspect(text, **prefs.model_dump())
    if report["signals"]:
        raise Blocked("untrusted_instruction")
    return {"status": status, "untrusted_text": render(text, report)}

