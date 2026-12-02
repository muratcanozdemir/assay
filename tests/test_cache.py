import pytest

from assay.cache import IntegrityError, Store, sha256


def test_put_get_roundtrip(tmp_path):
    store = Store(tmp_path)
    digest = store.put(b"hello")
    assert digest == sha256(b"hello")
    assert digest in store
    assert store.get(digest) == b"hello"


def test_put_is_idempotent(tmp_path):
    store = Store(tmp_path)
    assert store.put(b"x") == store.put(b"x")


def test_get_detects_corruption(tmp_path):
    store = Store(tmp_path)
    digest = store.put(b"original")
    store.path(digest).write_bytes(b"tampered")
    with pytest.raises(IntegrityError):
        store.get(digest)


def test_fetch_rejects_digest_mismatch_and_stores_nothing(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"payload")
    store = Store(tmp_path / "store")
    wrong = sha256(b"something else")
    with pytest.raises(IntegrityError):
        store.fetch(src.as_uri(), wrong)
    assert wrong not in store
    assert sha256(b"payload") not in store


def test_fetch_downloads_once_then_serves_from_cache(tmp_path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"payload")
    store = Store(tmp_path / "store")
    digest = sha256(b"payload")
    assert store.fetch(src.as_uri(), digest) == b"payload"
    src.unlink()  # a second fetch must not need the source
    assert store.fetch(src.as_uri(), digest) == b"payload"


@pytest.mark.parametrize("bad", ["", "abc", "Z" * 64, "../" + "a" * 61])
def test_path_rejects_non_digests(tmp_path, bad):
    with pytest.raises(ValueError):
        Store(tmp_path).path(bad)


def test_from_env_requires_variable(monkeypatch):
    monkeypatch.delenv("ASSAY_CACHE_DIR", raising=False)
    with pytest.raises(RuntimeError):
        Store.from_env()
