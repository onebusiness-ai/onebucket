"""Write the keys and certificates the environment needs, unless they are already there.

usage: python -m lib.keygen KEYS_DIR CERTS_DIR

KEYS_DIR   id_ed25519 (SSH host key for SFTP), ca.crt, client.crt and client.key
           (a client certificate whose common name is the policy "readwrite")
CERTS_DIR  the server's certificate directory: public.crt, private.key, CAs/ca.crt
"""
import datetime
import ipaddress
import os
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

keys, certs = sys.argv[1], sys.argv[2]


def write(path, blob):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(blob)
    os.chmod(path, 0o644)


def pem_key(key):
    return key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def pem_cert(cert):
    return cert.public_bytes(serialization.Encoding.PEM)


def name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def issue(subject, key, issuer, issuer_key, *extensions, ca=False):
    now = datetime.datetime.now(datetime.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(name(subject)).issuer_name(name(issuer))
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(minutes=5)).not_valid_after(now + datetime.timedelta(days=30))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    for ext in extensions:
        b = b.add_extension(ext, critical=False)
    return b.sign(issuer_key, hashes.SHA256())


target = os.path.join(keys, "id_ed25519")
if not os.path.exists(target):
    key = ed25519.Ed25519PrivateKey.generate()
    write(target, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                                    serialization.NoEncryption()))
print("host key ready:", target)

if not os.path.exists(os.path.join(certs, "public.crt")):
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca = issue("OneBucket regression CA", ca_key, "OneBucket regression CA", ca_key, ca=True)
    server_key = ec.generate_private_key(ec.SECP256R1())
    server = issue("ob-tls", server_key, "OneBucket regression CA", ca_key,
                   x509.SubjectAlternativeName([x509.DNSName("ob-tls"), x509.DNSName("localhost"),
                                                x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                   x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]))
    client_key = ec.generate_private_key(ec.SECP256R1())
    client = issue("readwrite", client_key, "OneBucket regression CA", ca_key,
                   x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]))
    # A client certificate from a CA the server does not know.
    rogue_ca_key = ec.generate_private_key(ec.SECP256R1())
    rogue_key = ec.generate_private_key(ec.SECP256R1())
    rogue = issue("readwrite", rogue_key, "Unknown CA", rogue_ca_key,
                  x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]))
    write(os.path.join(certs, "private.key"), pem_key(server_key))
    write(os.path.join(certs, "CAs", "ca.crt"), pem_cert(ca))
    write(os.path.join(keys, "ca.crt"), pem_cert(ca))
    write(os.path.join(keys, "client.crt"), pem_cert(client))
    write(os.path.join(keys, "client.key"), pem_key(client_key))
    write(os.path.join(keys, "rogue.crt"), pem_cert(rogue))
    write(os.path.join(keys, "rogue.key"), pem_key(rogue_key))
    write(os.path.join(certs, "public.crt"), pem_cert(server))  # last: marks the set complete
print("certificates ready:", certs)
