# Upstream release sync validation — 2026-09-22

Base: `4f701a3` (`Check pending Khala replies on every active conversation turn`)

All test commands below ran under `nice -n 19 taskset -c 20-71`. The local
environment was created with Python 3.12.3:

```text
uv venv --clear --python 3.12 .venv
uv pip install --python .venv/bin/python -e '.[test]'
```

## P1 — version contract and check command

`compatibility.json` now declares minimum Khala version 0.9.5 and capability
version 1 for `send_request_id` and `inbox_ack_read`. Focused tests cover
numeric ordering (`0.9.10 > 0.9.9`), rejection of 0.9.4, acceptance of 0.9.5
and 0.9.8, missing or malformed `KHALA_VERSION`, and CLI version output from
`khala-chatgpt check`.

```text
.venv/bin/python -m pytest -q tests/test_compat.py tests/test_sync_khala.py
................                                                         [100%]
16 passed in 0.47s
```

The test files were committed while both implementation modules were absent;
the RED run failed collection with `ModuleNotFoundError` for
`khala_chatgpt.compat` and `ImportError` for `scripts.sync_khala`.

## P2 — release synchronizer

The stubbed-HTTP tests prove that a digest mismatch and tag/CLI mismatch write
nothing, a below-minimum release is refused, an installed matching version is
not downloaded or rewritten, and a newer release atomically replaces both
0755 binaries before writing `khala-version.json`. They also cover dry-run
behavior.

Live command:

```text
.venv/bin/python scripts/sync_khala.py --dry-run --prefix "$sync_dry_dir"
Dry run: would install Khala 0.9.8 (v0.9.8, khala-link-linux-amd64, digest sha256:887911f1fc894a143a31b7d8a8542ef06fdd86938a655cd49ed74ecf3ec81ab7) into .../.sync-dry-run.I9gVU9
```

The temporary prefix remained empty and was removed. `--help` states that
service restarts remain the caller's responsibility.

## P3 — upstream v0.9.8

The release checkout was created with the requested command:

```text
git clone --depth 1 --branch v0.9.8 https://github.com/Dev-Jahn/khala-network.git .test-upstream
HEAD: c967756b3172dba1fbc2eec8bb4ca40d93c7541d
KHALA_VERSION=0.9.8
```

The public release snapshot intentionally omits `test/`; its README says the
test suites live on `dev`. Therefore the direct requested mailbox command first
failed because `.test-upstream/test/mailbox-compat.py` did not exist. The test
file was then restored from upstream `dev` while retaining the v0.9.8 release
CLI under test:

```text
git -C .test-upstream fetch --depth 1 origin dev
git -C .test-upstream restore --source=FETCH_HEAD -- test/mailbox-compat.py
KHALA_TEST_BIN="$PWD/.test-upstream/bin/khala" .venv/bin/python -m pytest -q
40 passed, 4 warnings in 5.21s

.venv/bin/python .test-upstream/test/mailbox-compat.py
Ran 11 tests in 3.002s
OK

cmp .test-upstream/bin/khala .test-upstream/plugin/bin/khala
PASS
```

No pre-existing test was changed. Two new focused unit-test files account for
16 of the 40 pytest cases. The four warnings are dependency deprecations in
Starlette, AnyIO, and MCP authentication settings; there were no test failures.

## P4 — dynamic workflow

`.github/workflows/test.yml` parsed successfully with PyYAML. It resolves the
latest release independently for each Python 3.11/3.12 job, validates a
`vX.Y.Z` tag, checks out that tag, restores the compatibility suite from
upstream `dev`, and retains pytest, `mailbox-compat.py`, and `cmp` steps. It
runs on pushes, pull requests, and daily at 04:17 UTC.

The exact release API request is:

```text
curl --fail --silent --show-error --location \
  --header "Accept: application/vnd.github+json" \
  --header "Authorization: Bearer ${GH_TOKEN}" \
  --header "X-GitHub-Api-Version: 2022-11-28" \
  https://api.github.com/repos/Dev-Jahn/khala-network/releases/latest
```

The equivalent unauthenticated live validation resolved `v0.9.8`. CI supplies
`${{ github.token }}` as `GH_TOKEN` to avoid the public unauthenticated rate
limit.
