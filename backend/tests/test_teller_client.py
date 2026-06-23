"""Unit tests for the Teller httpx client factory (app/core/teller.py)."""

import datetime as dt

import pytest

from app.core.config import settings
from app.core.teller import TellerCertificateError, get_teller_client


def _gen_self_signed(tmp_path) -> tuple[str, str]:
    """Generate a throwaway self-signed cert + key so the mTLS branch can load."""
    pytest.importorskip("cryptography")
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(dt.datetime(2020, 1, 1))
        .not_valid_after(dt.datetime(2035, 1, 1))
        .sign(key, hashes.SHA256())
    )
    certfile = tmp_path / "cert.pem"
    keyfile = tmp_path / "key.pem"
    certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    keyfile.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
    )
    return str(certfile), str(keyfile)


def test_client_uses_teller_base_url():
    with get_teller_client("my_token") as client:
        assert str(client.base_url).rstrip("/") == settings.TELLER_BASE_URL.rstrip("/")


def test_sandbox_needs_no_cert_even_when_paths_unset(monkeypatch):
    monkeypatch.setattr(settings, "TELLER_CERT_PATH", "")
    monkeypatch.setattr(settings, "TELLER_KEY_PATH", "")
    # Sandbox is the default and must construct without any cert files.
    with get_teller_client("tok", "sandbox") as client:
        assert client is not None


def test_live_loads_mtls_cert_when_paths_set(tmp_path, monkeypatch):
    certfile, keyfile = _gen_self_signed(tmp_path)
    monkeypatch.setattr(settings, "TELLER_CERT_PATH", certfile)
    monkeypatch.setattr(settings, "TELLER_KEY_PATH", keyfile)
    # Exercises the mTLS branch: httpx loads the cert chain at construction.
    with get_teller_client("tok", "production") as client:
        assert str(client.base_url).rstrip("/") == settings.TELLER_BASE_URL.rstrip("/")


def test_live_raises_when_certs_missing(monkeypatch):
    monkeypatch.setattr(settings, "TELLER_CERT_PATH", "")
    monkeypatch.setattr(settings, "TELLER_KEY_PATH", "")
    with pytest.raises(TellerCertificateError):
        get_teller_client("tok", "production")


def test_live_raises_when_cert_files_do_not_exist(monkeypatch):
    monkeypatch.setattr(settings, "TELLER_CERT_PATH", "/nope/cert.pem")
    monkeypatch.setattr(settings, "TELLER_KEY_PATH", "/nope/key.pem")
    with pytest.raises(TellerCertificateError):
        get_teller_client("tok", "production")
