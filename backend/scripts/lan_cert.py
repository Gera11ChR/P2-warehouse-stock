"""Local CA and server certificate for DMS-TELECOM LAN mode (red-deploy).

REQ-TLS-001. Usage:

    python lan_cert.py --out DIR --host 192.0.2.10 [--host dms.lan]
                       [--days 825] [--force-ca]

- Creates (or reuses) ``ca.key``/``ca.pem`` (10 years) and always issues a
  fresh ``server.key``/``server.pem`` whose SAN lists exactly the ``--host``
  values (IP addresses or DNS names, no wildcards), EKU serverAuth,
  validity <= 825 days.
- Private keys are written with mode 0600 and never follow symlinks.
- Refuses an output directory inside any git repository/worktree, a
  symlinked directory, or one writable by group/other.
- Uses only the existing ``cryptography`` dependency. Prints paths and the
  CA SHA-256 fingerprint (to verify on operator devices), never key material.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

MAX_SERVER_DAYS = 825
CA_DAYS = 3650
CA_NAME = "DMS-TELECOM LAN CA"
_DNS_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class CertError(Exception):
    """Refusal with a short, secret-free reason."""


def parse_host(value: str) -> x509.GeneralName:
    host = value.strip().lower()
    if not host:
        raise CertError("empty host")
    try:
        return x509.IPAddress(ipaddress.ip_address(host))
    except ValueError:
        pass
    labels = host.rstrip(".").split(".")
    if len(host) > 253 or not all(_DNS_LABEL.match(label) for label in labels):
        raise CertError(f"invalid host name: {value!r} (no wildcards)")
    return x509.DNSName(host.rstrip("."))


def _inside_git(path: Path) -> bool:
    return any((p / ".git").exists() for p in (path, *path.parents))


def prepare_out_dir(out: Path) -> Path:
    if out.is_symlink():
        raise CertError("output directory must not be a symlink")
    out = out.absolute()
    if _inside_git(out) or _inside_git(out.resolve()):
        raise CertError("output directory must be outside any git repository")
    if out.exists():
        info = out.stat()
        if not out.is_dir():
            raise CertError("output path is not a directory")
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise CertError(
                "output directory must be owned by you and not group/other writable"
            )
    else:
        out.mkdir(mode=0o700, parents=True)
    return out.resolve()


def _write(path: Path, data: bytes, mode: int) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW
    fd = os.open(path, flags, mode)
    try:
        os.fchmod(fd, mode)
        os.write(fd, data)
    finally:
        os.close(fd)


def _key_pem(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _new_ca(now: datetime) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, CA_NAME)])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=CA_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False, content_commitment=False,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return key, cert


def _load_ca(out: Path) -> tuple[ec.EllipticCurvePrivateKey, x509.Certificate]:
    key_path = out / "ca.key"
    info = key_path.lstat()
    if key_path.is_symlink() or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise CertError("ca.key must be a regular 0600 file owned by you")
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise CertError("ca.key is not an EC key produced by this tool")
    cert = x509.load_pem_x509_certificate((out / "ca.pem").read_bytes())
    return key, cert


def generate(
    out: Path,
    hosts: list[str],
    days: int = MAX_SERVER_DAYS,
    force_ca: bool = False,
    now: datetime | None = None,
) -> dict[str, str]:
    if not hosts:
        raise CertError("at least one --host is required")
    if not 1 <= days <= MAX_SERVER_DAYS:
        raise CertError(f"--days must be between 1 and {MAX_SERVER_DAYS}")
    names: list[x509.GeneralName] = []
    for host in hosts:
        name = parse_host(host)
        if name not in names:
            names.append(name)
    out = prepare_out_dir(out)
    now = now or datetime.now(UTC)

    ca_parts = [(out / "ca.key").exists(), (out / "ca.pem").exists()]
    if any(ca_parts) and not all(ca_parts) and not force_ca:
        raise CertError("incomplete CA in output directory (ca.key/ca.pem)")
    if all(ca_parts) and not force_ca:
        ca_key, ca_cert = _load_ca(out)
    else:
        ca_key, ca_cert = _new_ca(now)
        _write(out / "ca.key", _key_pem(ca_key), 0o600)
        _write(out / "ca.pem", ca_cert.public_bytes(serialization.Encoding.PEM), 0o644)

    key = ec.generate_private_key(ec.SECP256R1())
    first = names[0].value
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, str(first))]))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=days))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    _write(out / "server.key", _key_pem(key), 0o600)
    _write(out / "server.pem", cert.public_bytes(serialization.Encoding.PEM), 0o644)
    return {
        "ca_cert": str(out / "ca.pem"),
        "server_cert": str(out / "server.pem"),
        "server_key": str(out / "server.key"),
        "ca_sha256": ca_cert.fingerprint(hashes.SHA256()).hex(":").upper(),
        "server_not_after": cert.not_valid_after_utc.isoformat(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--host", required=True, action="append")
    parser.add_argument("--days", type=int, default=MAX_SERVER_DAYS)
    parser.add_argument("--force-ca", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = generate(args.out, args.host, args.days, args.force_ca)
    except CertError as exc:
        print(f"LAN_CERT_REFUSED: {exc}", file=sys.stderr)
        return 2
    for key, value in result.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
