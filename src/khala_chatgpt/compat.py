from importlib import resources
import json
from pathlib import Path
import re


# Shipped as package data so an installed (non-editable) bridge finds it; the
# repository root's compatibility.json is a symlink to this file.
CONTRACT_PATH = Path(str(resources.files("khala_chatgpt").joinpath("compatibility.json")))
VERSION = re.compile(r"\d+\.\d+\.\d+\Z")
VERSION_LINE = re.compile(r"^KHALA_VERSION=(\d+\.\d+\.\d+)$", re.MULTILINE)


def parse_version(version: str) -> tuple[int, int, int]:
    if not VERSION.fullmatch(version):
        raise ValueError(f"Invalid Khala version: {version!r}; expected X.Y.Z")
    return tuple(int(part) for part in version.split("."))


def read_cli_version(path: Path) -> str:
    try:
        contents = path.read_text()
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Cannot read Khala CLI version from {path}: {error}") from error
    matches = VERSION_LINE.findall(contents)
    if len(matches) != 1:
        raise ValueError(f"Khala CLI {path} must contain exactly one valid KHALA_VERSION=X.Y.Z line")
    return matches[0]


def require_minimum_version(path: Path, minimum: str) -> str:
    version = read_cli_version(path)
    if parse_version(version) < parse_version(minimum):
        raise ValueError(f"Khala CLI version {version} is below minimum version {minimum}")
    return version


def load_contract(path: Path = CONTRACT_PATH) -> dict:
    with path.open(encoding="utf-8") as stream:
        contract = json.load(stream)
    parse_version(contract["minimum_version"])
    return contract
