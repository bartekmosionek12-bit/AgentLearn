"""Export already trusted public Windows roots for an optional Docker build secret.

Does not export private keys or change any trust store.
"""
import ssl
from pathlib import Path

if not hasattr(ssl, "enum_certificates"):
    raise SystemExit("Windows only; set ADR_BUILD_CA to your approved PEM bundle on other OSes")
certificates = set()
for store in ("ROOT", "CA"):
    for data, encoding, trust in ssl.enum_certificates(store):
        if encoding == "x509_asn" and (trust is True or ssl.Purpose.SERVER_AUTH.oid in trust):
            certificates.add(ssl.DER_cert_to_PEM_cert(data))
destination = Path("data/build-ca.pem")
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text("\n".join(sorted(certificates)), encoding="ascii")
print(f"Exported {len(certificates)} public certificates to {destination}")
