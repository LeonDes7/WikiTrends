import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.unit.test_download import URL, downloader


@settings(max_examples=100, deadline=None)
@given(st.binary(max_size=5000), st.sets(st.integers(0, 5000), max_size=3))
def test_property_2_resumed_download(data: bytes, offsets: set[int]) -> None:
    n = len(data)
    cuts = [*sorted({k % n for k in offsets if n and k % n}), n]
    position = 0

    def serve(req: httpx.Request) -> httpx.Response:
        nonlocal position
        start = position
        position = cuts.pop(0)
        headers = {"Content-Length": str(n - start)}
        if start:
            assert req.headers["range"] == f"bytes={start}-"
            headers["Content-Range"] = f"bytes {start}-{n - 1}/{n}"
        return httpx.Response(206 if start else 200, headers=headers, content=data[start:position])

    with TemporaryDirectory() as root, downloader(serve) as client:
        result = client.download(URL, Path(root) / "dump", logical_key="dump")
        assert result.path.read_bytes() == data
        assert result.sha256 == hashlib.sha256(data).hexdigest()
        assert result.content_length == result.bytes == n
        assert not cuts
