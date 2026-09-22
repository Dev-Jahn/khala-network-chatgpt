import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from khala_chatgpt.compat import parse_version, read_cli_version, require_minimum_version


@pytest.mark.parametrize(("left", "right", "newer"), [
    ("0.9.10", "0.9.9", True),
    ("0.9.5", "0.9.5", False),
    ("0.9.4", "0.9.5", False),
])
def test_versions_compare_numerically(left, right, newer):
    assert (parse_version(left) > parse_version(right)) is newer


@pytest.mark.parametrize(("version", "accepted"), [
    ("0.9.4", False),
    ("0.9.5", True),
    ("0.9.8", True),
])
def test_cli_minimum_version(tmp_path, version, accepted):
    cli = tmp_path / "khala"
    cli.write_text(f"#!/bin/sh\nKHALA_VERSION={version}\n")
    if accepted:
        assert require_minimum_version(cli, "0.9.5") == version
    else:
        with pytest.raises(ValueError, match=r"0\.9\.4.*minimum.*0\.9\.5"):
            require_minimum_version(cli, "0.9.5")


@pytest.mark.parametrize("contents", [
    "#!/bin/sh\n",
    "KHALA_VERSION=not-a-version\n",
    "KHALA_VERSION=0.9.5 trailing\n",
])
def test_cli_version_requires_a_clear_valid_assignment(tmp_path, contents):
    cli = tmp_path / "khala"
    cli.write_text(contents)
    with pytest.raises(ValueError, match="KHALA_VERSION"):
        read_cli_version(cli)


def test_check_reports_cli_version(monkeypatch, capsys, tmp_path):
    from khala_chatgpt import __main__

    cli = tmp_path / "khala"
    cli.write_text("#!/bin/sh\nKHALA_VERSION=0.9.8\n")
    settings = SimpleNamespace(khala_bin=cli, transport="stdio")
    monkeypatch.setattr(__main__, "load_settings", lambda path: settings)
    monkeypatch.setattr(__main__, "Bridge", lambda value: SimpleNamespace(node="chatgpt"))
    monkeypatch.setattr("sys.argv", ["khala-chatgpt", "check", "--config", str(tmp_path / "config.toml")])

    __main__.main()

    assert "Khala CLI version=0.9.8" in capsys.readouterr().out


def test_contract_is_package_data_and_root_symlink():
    from importlib import resources
    from khala_chatgpt.compat import CONTRACT_PATH, load_contract
    root = Path(__file__).resolve().parents[1]
    packaged = resources.files("khala_chatgpt").joinpath("compatibility.json")
    assert packaged.is_file()
    assert Path(str(packaged)) == CONTRACT_PATH
    link = root / "compatibility.json"
    assert link.is_symlink() and link.resolve() == CONTRACT_PATH.resolve()
    assert load_contract()["minimum_version"] == json.loads(packaged.read_text())["minimum_version"]
