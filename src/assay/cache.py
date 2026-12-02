"""Content-addressed blob store.

Blobs are keyed by their SHA-256 digest. Every read re-hashes the bytes, so a
corrupted or swapped file fails loudly instead of flowing into an analysis.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import urllib.request
from pathlib import Path

ENV_VAR = "ASSAY_CACHE_DIR"


class IntegrityError(Exception):
    """Bytes do not match the digest they were requested or stored under."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Store:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    @classmethod
    def from_env(cls) -> Store:
        root = os.environ.get(ENV_VAR)
        if not root:
            raise RuntimeError(f"{ENV_VAR} is not set; export it in your shell")
        return cls(Path(root))

    def path(self, digest: str) -> Path:
        if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
            raise ValueError(f"not a sha256 hex digest: {digest!r}")
        return self.root / "sha256" / digest[:2] / digest

    def __contains__(self, digest: str) -> bool:
        return self.path(digest).is_file()

    def put(self, data: bytes) -> str:
        digest = sha256(data)
        target = self.path(digest)
        if target.is_file():
            return digest
        target.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temp file in the same directory, then rename: a crash
        # never leaves a partial blob under a valid digest.
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return digest

    def get(self, digest: str) -> bytes:
        data = self.path(digest).read_bytes()
        actual = sha256(data)
        if actual != digest:
            raise IntegrityError(f"blob {digest} hashes to {actual}")
        return data

    def fetch(self, url: str, digest: str) -> bytes:
        """Return the blob for `digest`, downloading from `url` if absent.

        The digest is the pin: a download that hashes differently is rejected
        and nothing is stored.
        """
        if digest in self:
            return self.get(digest)
        with urllib.request.urlopen(url) as response:
            data = response.read()
        actual = sha256(data)
        if actual != digest:
            raise IntegrityError(f"{url} hashes to {actual}, pinned {digest}")
        self.put(data)
        return data
