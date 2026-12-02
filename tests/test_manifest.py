import json

import pytest

from assay.manifest import Manifest


def make() -> Manifest:
    return Manifest(name="m", inputs={"b": "2", "a": "1"}, tools={"t": "1.0"}, outputs={"o.csv": "3"})


def test_roundtrip():
    m = make()
    assert Manifest.from_json(m.to_json()) == m


def test_json_is_deterministic():
    m = make()
    reordered = Manifest(name="m", inputs={"a": "1", "b": "2"}, tools={"t": "1.0"}, outputs={"o.csv": "3"})
    assert m.to_json() == reordered.to_json()


def test_rejects_unknown_schema():
    raw = json.loads(make().to_json())
    raw["schema_version"] = 99
    with pytest.raises(ValueError):
        Manifest.from_json(json.dumps(raw))
