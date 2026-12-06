"""Write an SSH host key for the SFTP server, unless one is already there."""
import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

target = os.path.join(sys.argv[1], "id_ed25519")
if not os.path.exists(target):
    key = ed25519.Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                            serialization.NoEncryption())
    with open(target, "wb") as f:
        f.write(pem)
    os.chmod(target, 0o644)
print("host key ready:", target)
