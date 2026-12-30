"""Exercise the actual broker's TLS handshake with an isolated local test peer."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import socket
import ssl

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from app.browser import proxy


@pytest.mark.parametrize("host", ["portal.example", "mismatch.example"])
def test_tls_pinning(tmp_path, monkeypatch, host):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "portal.example")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("portal.example")]), False)
            .sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    path = tmp_path / "local.pem"
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()) + pem)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(path)
    path.unlink()
    seen = []
    server.set_servername_callback(lambda sslobj, hostname, ctx: seen.append(hostname))
    peer, local = socket.socketpair()
    peer.settimeout(5)

    def serve():
        with peer:
            try:
                with server.wrap_socket(peer, server_side=True) as tls:
                    return tls.recv(1)
            except ssl.SSLError:
                return None

    def connect(address):
        assert address == ("8.8.8.8", 443)

    # The socket pair is already connected. Check the intended address and
    # hand the real socket to TLS without opening any external connection.
    class LocalSocket(socket.socket):
        def connect(self, address):
            connect(address)

    raw = LocalSocket(fileno=local.detach())
    broker = proxy.PinnedHTTPS(host, "8.8.8.8")
    assert broker._context.check_hostname and broker._context.verify_mode == ssl.CERT_REQUIRED
    broker._context.load_verify_locations(cadata=pem.decode())
    monkeypatch.setattr(proxy, "socket", SimpleNamespace(
        AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM, socket=lambda *_: raw))
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(serve)
        try:
            if host == "portal.example":
                broker.connect()
                broker.sock.sendall(b"x")
                assert future.result(timeout=6) == b"x"
            else:
                with pytest.raises(ssl.SSLCertVerificationError):
                    broker.connect()
        finally:
            broker.close()
            raw.close()
    assert seen == [host]

