"""HTTPS between the company's apps and the console, on the company network.

The console makes its own certificate (data_dir/tls, valid 10 years). Browsers do not know it: the install page
stays on HTTP, the administrator accepts the certificate once. The apps do know it: it travels in the
configuration file, and they trust that certificate only (whatever the address they reach the console at), so
passwords and the company's API key never cross the network in clear, and another computer cannot pretend to
be the console.
"""

import base64
import hashlib
import ipaddress
import ssl
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from .config import get_settings


def _dir() -> Path:
    return get_settings().data_dir / "tls"


def cert_path() -> Path:
    return _dir() / "console.pem"


def key_path() -> Path:
    return _dir() / "console-key.pem"


def enabled() -> bool:
    return bool(get_settings().https_port) and cert_path().exists()


def ensure(names: list[str]) -> None:
    """The console's certificate, made once (the apps keep trusting it: it is not renewed when names change)."""
    if cert_path().exists() and key_path().exists():
        return
    _dir().mkdir(mode=0o700, exist_ok=True)
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Sourcia console")])
    alt = []
    for name in {"localhost", "127.0.0.1", *names}:
        try:
            alt.append(x509.IPAddress(ipaddress.ip_address(name)))
        except ValueError:
            alt.append(x509.DNSName(name))
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=3650))
        .add_extension(x509.SubjectAlternativeName(alt), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    key_path().write_bytes(
        key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    key_path().chmod(0o600)
    cert_path().write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def certificate() -> str | None:
    return cert_path().read_text() if enabled() else None


def pin() -> str | None:
    """The certificate's public key, as curl pins it (--pinnedpubkey): the install command trusts it only."""
    if not enabled():
        return None
    key = x509.load_pem_x509_certificate(cert_path().read_bytes()).public_key()
    der = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return "sha256//" + base64.b64encode(hashlib.sha256(der).digest()).decode()


def https_url(url: str) -> str:
    """The console's HTTPS address, from the one the administrator set (same computer, HTTPS port)."""
    parts = urlsplit(url if "://" in url else f"http://{url}")
    return urlunsplit(("https", f"{parts.hostname}:{get_settings().https_port}", "", "", ""))


def http_url(url: str) -> str:
    """The address for the install links: the console's HTTP port, which browsers open without a warning."""
    s = get_settings()
    parts = urlsplit(url)
    if not (enabled() and s.http_port and parts.scheme == "https" and parts.port == s.https_port):
        return url
    return urlunsplit(("http", f"{parts.hostname}:{s.http_port}", "", "", ""))


def context(certificate_pem: str) -> ssl.SSLContext:
    """For an app: trusts the console's certificate only. The address is not checked against the certificate
    (the console may be reached by its IP address or its name); the certificate itself is."""
    ctx = ssl.create_default_context(cadata=certificate_pem)
    ctx.check_hostname = False
    return ctx
