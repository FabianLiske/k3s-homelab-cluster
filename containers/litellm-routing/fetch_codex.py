"""Extract the pinned official App Server binary after checking npm integrity."""
import base64
import hashlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path


VERSION = "0.173.0"
ARCHIVE = {
    "amd64": ("x64", "1iXZmfXdp3fWRIAeqrExaXVubw695SpJS/HEMM7dfwTVkUdbGK1fVLkQIFT68HNwOAUkHZpvjEDargiRzNfBAg=="),
    "arm64": ("arm64", "OBxW5N8u2/HvI7NPfcZbT7xivaOZhaM53CYtbzsK/V4iSAKd9YndG72gZNuP9hUFm9bDyj5Zk+uUALxaV/NB7g=="),
}
arch, output = sys.argv[1:]
suffix, integrity = ARCHIVE[arch]
url = f"https://registry.npmjs.org/@openai/codex/-/codex-{VERSION}-linux-{suffix}.tgz"
with tempfile.TemporaryFile() as archive:
    digest = hashlib.sha512()
    with urllib.request.urlopen(url, timeout=60) as response:
        while chunk := response.read(1024 * 1024):
            digest.update(chunk)
            archive.write(chunk)
    if digest.digest() != base64.b64decode(integrity):
        raise ValueError("Codex package integrity verification failed")
    archive.seek(0)
    with tarfile.open(fileobj=archive, mode="r|gz") as tar:
        for member in tar:
            if member.isfile() and "/vendor/" in member.name and Path(member.name).name == "codex":
                with tar.extractfile(member) as source, open(output, "wb") as target:
                    shutil.copyfileobj(source, target)
                break
        else:
            raise ValueError("Codex binary missing from the package")
