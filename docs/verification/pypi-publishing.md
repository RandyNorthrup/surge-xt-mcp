# PyPI publishing verification

Checked on November 29, 2026. The package is published as [`surge-xt-mcp` on PyPI](https://pypi.org/project/surge-xt-mcp/). The tests of the 0.2.1 code are in the [0.2.1 release verification](release-0.2.1.md).

## How a release reaches PyPI

The owner's PyPI account trusts one publisher: the `release.yml` workflow of `RandyNorthrup/surge-xt-mcp`, running in the `pypi` environment. No PyPI token exists in the repository or its settings.

When a version tag is pushed, the release workflow builds and tests the wheel and publishes a GitHub Release. A second job then downloads the files of that release, checks them against `SHA256SUMS.txt` and uploads the same files to PyPI with a short-lived OIDC token. Only that job can request the token, and it runs no project code. Running the workflow by hand with a tag publishes a release that already exists.

## Results

| Check | Result |
| --- | --- |
| Publishing job, run by hand for `v0.2.0` | [Run 46294941206](https://github.com/RandyNorthrup/surge-xt-mcp/actions/runs/46294941206) succeeded. It downloaded the two release files, verified both checksums and uploaded them. The build job was skipped, as intended for a manual run. This created the project on PyPI. |
| Same files on both sides | PyPI reports SHA-256 `fefac1ed…b0253d` for the wheel and `8ddc6476…6e9bf2` for the source archive. Both equal the entries in the GitHub Release's `SHA256SUMS.txt`. |
| Tag `v0.2.1` | [Run 46314617653](https://github.com/RandyNorthrup/surge-xt-mcp/actions/runs/46314617653) built and tested the wheel, published the GitHub Release and then uploaded the same two files to PyPI. PyPI reports SHA-256 `3eb4015e…14b04d5` for the wheel and `bcebd5e9…fd369a` for the source archive, equal to that release's `SHA256SUMS.txt`. |
| 0.2.1 from PyPI | `uvx surge-xt-mcp@latest --version` printed `surge-xt-mcp 0.2.1`. The installed package's description has no relative link or image, and its 19 repository links name the `v0.2.1` tag. Two server processes started from that installation shared one reply port in the two-client test. |
| Install from PyPI | `uvx surge-xt-mcp --version`, `uvx surge-xt-mcp@latest --version`, `uv tool install surge-xt-mcp` and `pip install surge-xt-mcp` each produced a working `surge-xt-mcp 0.2.0`. |
| Client commands in the README | `claude mcp add`, `codex mcp add`, `gemini mcp add`, `grok mcp add`, `opencode mcp add` and `code --add-mcp` were each run with the README's arguments against scratch configuration. Each wrote an entry that launches `uvx surge-xt-mcp`. |
| Package description for 0.2.1 | The built wheel's description has no relative link or image. Its images point at `raw.githubusercontent.com/…/v0.2.1/assets/` and its links at `…/blob/v0.2.1/`. `twine check --strict` passed for the wheel and the source archive. |
| Publishing step with a planted asset | With an extra wheel and a text file added to a copy of the v0.2.0 release files, only the two packages named in `SHA256SUMS.txt` reached the upload folder. |
| Description drill | A wheel rebuilt without the link rewrite failed the package-description test, and the restored build passed. [Drill transcript](release-drills.md) |

## Scope of this record

- Both ways into the publishing job were exercised: by hand for `v0.2.0` and from the tag for `v0.2.1`.
- The README's downloads badge counts GitHub release downloads. The PyPI statistics services list a new package a day or more after its first release.
- Grok CLI read the publishing change with read-only tools. Its point about the publishing job led to the planted-asset check above: the job now uploads only the files named in `SHA256SUMS.txt`. Its other points concerned the server code and are listed in the [0.2.1 release verification](release-0.2.1.md).

## Repeat the checks

```console
uv build --no-sources
uvx twine check --strict dist/*
uvx surge-xt-mcp --version
```

To publish an existing release again, for example after a failed upload, run the Release workflow by hand with its tag. Files PyPI already has are skipped.
