import hashlib
import json
from pathlib import Path

import pytest

from scripts import sync_khala


REPOSITORY = "Dev-Jahn/khala-network"
API = f"https://api.github.com/repos/{REPOSITORY}"
RAW = f"https://raw.githubusercontent.com/{REPOSITORY}/v0.9.8/bin/khala"
ASSET_URL = "https://github.example/khala-link-linux-amd64"


def sha256(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def stub_release(monkeypatch, *, version="0.9.8", cli_version=None, digest=None):
    cli = f"#!/bin/sh\nKHALA_VERSION={cli_version or version}\n".encode()
    link = b"native khala-link"
    release = {
        "tag_name": f"v{version}",
        "assets": [{
            "name": "khala-link-linux-amd64",
            "browser_download_url": ASSET_URL,
            "digest": digest or sha256(link),
        }],
    }
    json_responses = {
        f"{API}/releases/latest": release,
        f"{API}/releases/tags/v{version}": release,
        f"{API}/git/ref/tags/v{version}": {"object": {"sha": "abc123"}},
    }
    byte_responses = {
        f"https://raw.githubusercontent.com/{REPOSITORY}/v{version}/bin/khala": cli,
        ASSET_URL: link,
    }
    monkeypatch.setattr(sync_khala, "fetch_json", lambda url: json_responses[url])
    monkeypatch.setattr(sync_khala, "fetch_bytes", lambda url: byte_responses[url])
    monkeypatch.setattr(sync_khala.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sync_khala.platform, "machine", lambda: "x86_64")
    return cli, link


def test_digest_mismatch_writes_nothing(monkeypatch, tmp_path):
    stub_release(monkeypatch, digest="sha256:" + "0" * 64)

    with pytest.raises(ValueError, match="digest mismatch"):
        sync_khala.sync(tmp_path, "latest")

    assert list(tmp_path.iterdir()) == []


def test_tag_and_cli_version_must_match(monkeypatch, tmp_path):
    stub_release(monkeypatch, cli_version="0.9.7")

    with pytest.raises(ValueError, match="tag.*CLI version"):
        sync_khala.sync(tmp_path, "latest")

    assert list(tmp_path.iterdir()) == []


def test_release_below_minimum_is_refused(monkeypatch, tmp_path):
    stub_release(monkeypatch, version="0.9.4")

    with pytest.raises(ValueError, match=r"0\.9\.4.*minimum.*0\.9\.5"):
        sync_khala.sync(tmp_path, "0.9.4")

    assert list(tmp_path.iterdir()) == []


def test_same_version_is_up_to_date_without_writes(monkeypatch, tmp_path):
    stub_release(monkeypatch)
    metadata = tmp_path / "khala-version.json"
    metadata.write_text(json.dumps({"version": "0.9.8"}) + "\n")
    before = metadata.stat().st_mtime_ns
    monkeypatch.setattr(sync_khala, "fetch_bytes", lambda url: pytest.fail("downloaded an up-to-date release"))

    result = sync_khala.sync(tmp_path, "latest")

    assert result == "Khala 0.9.8 is up to date"
    assert metadata.stat().st_mtime_ns == before
    assert json.loads(metadata.read_text()) == {"version": "0.9.8"}


def test_newer_release_replaces_both_files_and_writes_metadata(monkeypatch, tmp_path):
    cli, link = stub_release(monkeypatch)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "khala").write_bytes(b"old cli")
    (bin_dir / "khala-link").write_bytes(b"old link")

    result = sync_khala.sync(tmp_path, "latest", now=lambda: "2026-09-22T12:00:00Z")

    assert "updated Khala 0.9.8" in result
    assert (bin_dir / "khala").read_bytes() == cli
    assert (bin_dir / "khala-link").read_bytes() == link
    assert (bin_dir / "khala").stat().st_mode & 0o777 == 0o755
    assert (bin_dir / "khala-link").stat().st_mode & 0o777 == 0o755
    assert not list(bin_dir.glob(".*.tmp"))
    assert json.loads((tmp_path / "khala-version.json").read_text()) == {
        "version": "0.9.8",
        "tag_sha": "abc123",
        "digests": {"khala": sha256(cli), "khala-link": sha256(link)},
        "installed_at": "2026-09-22T12:00:00Z",
    }


def test_dry_run_does_not_write(monkeypatch, tmp_path):
    stub_release(monkeypatch)

    result = sync_khala.sync(tmp_path, "latest", dry_run=True)

    assert "would install Khala 0.9.8" in result
    assert list(tmp_path.iterdir()) == []
