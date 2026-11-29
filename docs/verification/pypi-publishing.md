# PyPI publishing verification

Checked on November 29, 2026. The package is published as [`surge-xt-mcp` on PyPI](https://pypi.org/project/surge-xt-mcp/). Earlier record: [0.2.0 release verification](release-0.2.0.md).

## How a release reaches PyPI

The owner's PyPI account trusts one publisher: the `release.yml` workflow of `RandyNorthrup/surge-xt-mcp`, running in the `pypi` environment. No PyPI token exists in the repository or its settings.

When a version tag is pushed, the release workflow builds and tests the wheel and publishes a GitHub Release. A second job then downloads the files of that release, checks them against `SHA256SUMS.txt` and uploads the same files to PyPI with a short-lived OIDC token. Only that job can request the token, and it runs no project code. Running the workflow by hand with a tag publishes a release that already exists.

## Results

| Check | Result |
| --- | --- |
| Publishing job, run by hand for `v0.2.0` | [Run 46294941206](https://github.com/RandyNorthrup/surge-xt-mcp/actions/runs/46294941206) succeeded. It downloaded the two release files, verified both checksums and uploaded them. The build job was skipped, as intended for a manual run. This created the project on PyPI. |
| Same files on both sides | PyPI reports SHA-256 `fefac1ed…b0253d` for the wheel and `8ddc6476…6e9bf2` for the source archive. Both equal the entries in the GitHub Release's `SHA256SUMS.txt`. |
| Install from PyPI | `uvx surge-xt-mcp --version`, `uvx surge-xt-mcp@latest --version`, `uv tool install surge-xt-mcp` and `pip install surge-xt-mcp` each produced a working `surge-xt-mcp 0.2.0`. |
| Client commands in the README | `claude mcp add`, `codex mcp add`, `gemini mcp add`, `grok mcp add`, `opencode mcp add` and `code --add-mcp` were each run with the README's arguments against scratch configuration. Each wrote an entry that launches `uvx surge-xt-mcp`. |
| Package description for 0.2.1 | The built wheel's description has no relative link or image. Its images point at `raw.githubusercontent.com/…/v0.2.1/assets/` and its links at `…/blob/v0.2.1/`. `twine check --strict` passed for the wheel and the source archive. |
| Windows, Python 3.12.14, built 0.2.1 wheel installed, disposable Surge XT 1.3.4 CLI, real surgepy | 150 passed, 1 skipped. The skipped test measures audio in an isolated JACK graph on Linux. |
| Windows, Python 3.11, 3.12, 3.13 and 3.14, no synth | 147 passed and 4 opt-in synth tests skipped on each. |
| Static and supply chain | Ruff lint, Ruff format, strict mypy and actionlint passed. `pip-audit` found no known vulnerabilities in the locked runtime requirements. |
| Regression sensitivity | Five injected defects each failed the test that guards them, including a wheel rebuilt without the link rewrite. [Drill transcript](release-drills.md) |

## Limits of this evidence

- The tag-triggered path, where the build job hands over to the publishing job, runs for the first time with `v0.2.1`. The manual path exercised the same publishing job.
- The 0.2.0 page on PyPI shows that release's README, whose two images and nine relative links do not resolve outside the repository. A published version cannot be replaced, so 0.2.1 carries the corrected description.
- Download statistics services had not listed the package on its first day. The README's downloads badge therefore still counts GitHub release downloads.
- An independent Grok review of the source and of this change was still running when these checks were recorded. Its outcome is on the pull request.

## Repeat the checks

```console
uv build --no-sources
uvx twine check --strict dist/*
uvx surge-xt-mcp --version
```

To publish an existing release again, for example after a failed upload, run the Release workflow by hand with its tag. Files PyPI already has are skipped.
