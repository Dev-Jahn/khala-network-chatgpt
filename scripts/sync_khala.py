#!/usr/bin/env python3
"""Install a compatible Khala CLI and khala-link release."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sys
import tempfile
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from khala_chatgpt.compat import load_contract, parse_version, read_cli_version  # noqa: E402


API_ROOT = "https://api.github.com/repos"
RAW_ROOT = "https://raw.githubusercontent.com"


def _request(url: str) -> Request:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "khala-sync/1"}
    token = os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return Request(url, headers=headers)


def fetch_bytes(url: str) -> bytes:
    with urlopen(_request(url), timeout=60) as response:
        return response.read()


def fetch_json(url: str) -> dict:
    try:
        return json.loads(fetch_bytes(url))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid JSON from {url}: {error}") from error


def host_asset_name() -> str:
    systems = {"Linux": "linux", "Darwin": "darwin"}
    machines = {"x86_64": "amd64", "AMD64": "amd64", "arm64": "arm64", "aarch64": "arm64"}
    system = platform.system()
    machine = platform.machine()
    if system not in systems or machine not in machines:
        raise ValueError(f"Unsupported host platform: {system} {machine}")
    return f"khala-link-{systems[system]}-{machines[machine]}"


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _release(repository: str, requested: str) -> tuple[dict, str]:
    if requested == "latest":
        url = f"{API_ROOT}/{repository}/releases/latest"
    else:
        requested = requested.removeprefix("v")
        parse_version(requested)
        url = f"{API_ROOT}/{repository}/releases/tags/v{requested}"
    release = fetch_json(url)
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag.startswith("v"):
        raise ValueError("GitHub release has no valid vX.Y.Z tag")
    version = tag[1:]
    parse_version(version)
    if requested != "latest" and version != requested:
        raise ValueError(f"Requested version {requested} resolved to unexpected tag {tag}")
    return release, version


def _asset(release: dict, name: str) -> dict:
    matches = [asset for asset in release.get("assets", []) if asset.get("name") == name]
    if len(matches) != 1:
        raise ValueError(f"Release must contain exactly one {name} asset")
    asset = matches[0]
    digest = asset.get("digest")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError(f"Release asset {name} has no valid sha256 digest")
    if not isinstance(asset.get("browser_download_url"), str):
        raise ValueError(f"Release asset {name} has no download URL")
    return asset


def _installed_version(prefix: Path) -> str | None:
    metadata = prefix / "khala-version.json"
    if not metadata.exists():
        return None
    try:
        value = json.loads(metadata.read_text()).get("version")
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Cannot read installed Khala metadata {metadata}: {error}") from error
    if not isinstance(value, str):
        raise ValueError(f"Installed Khala metadata {metadata} has no version")
    parse_version(value)
    return value


def _replace(path: Path, data: bytes, mode: int) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temporary_path.chmod(mode)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def sync(prefix: Path, requested: str = "latest", dry_run: bool = False,
         now=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")) -> str:
    prefix = Path(prefix)
    contract = load_contract()
    repository = contract["repository"]
    minimum = contract["minimum_version"]
    release, version = _release(repository, requested)
    if parse_version(version) < parse_version(minimum):
        raise ValueError(f"Khala version {version} is below minimum version {minimum}")

    asset_name = host_asset_name()
    asset = _asset(release, asset_name)
    if _installed_version(prefix) == version:
        return f"Khala {version} is up to date"

    tag = f"v{version}"
    tag_ref = fetch_json(f"{API_ROOT}/{repository}/git/ref/tags/{tag}")
    try:
        tag_sha = tag_ref["object"]["sha"]
    except (KeyError, TypeError):
        raise ValueError(f"GitHub tag reference {tag} has no SHA") from None
    cli = fetch_bytes(f"{RAW_ROOT}/{repository}/{tag}/bin/khala")
    link = fetch_bytes(asset["browser_download_url"])

    descriptor, temporary = tempfile.mkstemp()
    os.close(descriptor)
    temporary_path = Path(temporary)
    try:
        temporary_path.write_bytes(cli)
        cli_version = read_cli_version(temporary_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    if cli_version != version:
        raise ValueError(f"Release tag {tag} does not match CLI version {cli_version}")
    link_digest = _sha256(link)
    if link_digest != asset["digest"]:
        raise ValueError(f"khala-link digest mismatch: expected {asset['digest']}, got {link_digest}")

    cli_digest = _sha256(cli)
    if dry_run:
        return (f"Dry run: would install Khala {version} ({tag}, {asset_name}, "
                f"digest {link_digest}) into {prefix}")

    existed = (prefix / "bin" / "khala").exists() or (prefix / "bin" / "khala-link").exists()
    bin_dir = prefix / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    _replace(bin_dir / "khala", cli, 0o755)
    _replace(bin_dir / "khala-link", link, 0o755)
    metadata = {
        "version": version,
        "tag_sha": tag_sha,
        "digests": {"khala": cli_digest, "khala-link": link_digest},
        "installed_at": now(),
    }
    _replace(prefix / "khala-version.json", (json.dumps(metadata, indent=2) + "\n").encode(), 0o644)
    action = "updated" if existed else "installed"
    return f"{action} Khala {version}: khala and {asset_name} in {bin_dir}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Install or update compatible Khala binaries from a GitHub release.",
        epilog="This script does not restart services; restarting them is the caller's responsibility.",
    )
    parser.add_argument("--prefix", required=True, type=Path,
                        help="installation prefix (writes PREFIX/bin and PREFIX/khala-version.json)")
    parser.add_argument("--version", default="latest", metavar="X.Y.Z",
                        help="release version, or latest (default: latest)")
    parser.add_argument("--dry-run", action="store_true", help="validate and report without writing files")
    args = parser.parse_args()
    try:
        print(sync(args.prefix, args.version, args.dry_run))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
