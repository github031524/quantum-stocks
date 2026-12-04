#!/usr/bin/env python3
"""Make site/index.html: the page with today's data sealed behind a password.

The data (screen.json + pipeline.json) is encrypted with AES-256-GCM using a
key made from PAGE_PASSWORD (PBKDF2-SHA256, 600,000 rounds). The browser
decrypts it with the same password using its built-in Web Crypto.

Env: PAGE_PASSWORD (required).
"""
import base64
import json
import os
import pathlib
import secrets
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ROOT = pathlib.Path(__file__).resolve().parent.parent
ROUNDS = 600_000
# Fixed, public salt so "remember me" keeps working from day to day.
SALT = bytes.fromhex("6b3f0c2e9d1a47c58e2f71b4a0d39c56")


def main():
    password = os.environ.get("PAGE_PASSWORD")
    if not password:
        sys.exit("PAGE_PASSWORD is not set. Add it under Settings > Secrets and variables > Actions.")
    payload = {
        "screen": json.loads((ROOT / "data" / "screen.json").read_text()),
        "pipeline": json.loads((ROOT / "data" / "pipeline.json").read_text()),
    }
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=SALT, iterations=ROUNDS).derive(password.encode())
    iv = secrets.token_bytes(12)
    ct = AESGCM(key).encrypt(iv, json.dumps(payload).encode(), None)
    b64 = lambda b: base64.b64encode(b).decode()
    sealed = {"salt": b64(SALT), "iv": b64(iv), "ct": b64(ct), "rounds": ROUNDS}

    page = (ROOT / "index.html").read_text()
    marker = "<!-- SEALED_DATA -->"
    if marker not in page:
        sys.exit("index.html is missing the SEALED_DATA marker")
    page = page.replace(marker, "<script>window.__QD_SEALED__=" + json.dumps(sealed) + ";</script>")
    out = ROOT / "site"
    out.mkdir(exist_ok=True)
    (out / "index.html").write_text(page)
    (out / "robots.txt").write_text((ROOT / "robots.txt").read_text())
    (out / ".nojekyll").write_text("")
    print(f"site/index.html written ({len(page)} bytes)")


if __name__ == "__main__":
    main()
