"""TLS adapter loaded by the existing isolated child. No system trust changes."""

import ssl
import sys
from datetime import UTC, datetime, timedelta
from ipaddress import ip_address
from pathlib import Path


def issue(root):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    now = datetime.now(UTC)
    pem = serialization.Encoding.PEM
    signer = ec.generate_private_key(ec.SECP256R1())
    key = ec.generate_private_key(ec.SECP256R1())
    ca = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Sage Path temporary lab")])
    leaf = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])

    def cert(name, public):
        return (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(ca)
            .serial_number(x509.random_serial_number())
            .public_key(public)
            .not_valid_before(now - timedelta(minutes=2))
            .not_valid_after(now + timedelta(minutes=75))
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public), critical=False)
            .add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
                critical=False,
            )
        )

    authority = (
        cert(ca, signer.public_key())
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, False, False),
            critical=True,
        )
        .sign(signer, hashes.SHA256())
    )
    server = (
        cert(leaf, key.public_key())
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))]), critical=False
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(signer, hashes.SHA256())
    )
    with (root / "server.pem").open("xb") as out:
        out.write(
            key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        )
        out.write(server.public_bytes(pem))
    return authority.public_bytes(pem).decode(), server.public_bytes(serialization.Encoding.DER)


def apply(app, name):
    """Reuse PWA-1's local-only threaded WSGI server and shutdown logic."""
    root = Path(name)
    if (
        root != Path.cwd().parents[1]
        or root.resolve() != root
        or root.parent != Path("/private/tmp")
    ):
        raise RuntimeError
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(root / "server.pem")
    child = sys.modules["__main__"]

    class HTTPS(child._Server):
        def server_bind(self):
            super().server_bind()
            self.base_environ["HTTPS"] = "on"

        def server_activate(self):
            super().server_activate()
            (root / "bound").touch()

        def finish_request(self, request, address):
            request.settimeout(10)
            try:
                with ctx.wrap_socket(request, server_side=True) as connection:
                    self.RequestHandlerClass(connection, address, self)
            except OSError:
                pass

    child._Server = HTTPS
    original = app.wsgi_app
    host = app.config["PRACTICE_DESKTOP_HOSTS"].removeprefix("https://")

    def local(environ, respond):
        if (
            environ["wsgi.url_scheme"] != "https"
            or environ.get("HTTP_HOST") != host
            or environ["REMOTE_ADDR"] != "127.0.0.1"
        ):
            respond("400 Bad Request", [])
            return [b""]
        if environ["PATH_INFO"] != "/practice/desktop/" or environ["REQUEST_METHOD"] != "GET":
            return original(environ, respond)

        def observed(status, headers, exc_info=None):
            answer = respond(status, headers, exc_info)
            if status.startswith("200 ") and ("X-StudyTracker-Desktop", "1") in headers:
                (root / "entered").touch()
            return answer

        return original(environ, observed)

    app.wsgi_app = local
