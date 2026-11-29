# Contributing

Thanks for helping make Surge XT easier to drive from an AI assistant. Bug reports, new recipe ideas and pull requests are all welcome.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```console
git clone https://github.com/RandyNorthrup/surge-xt-mcp
cd surge-xt-mcp
uv sync --locked --extra dev
```

## Check your change

Run the same gates CI runs.

```console
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy
```

The default suite needs no synth. It uses real UDP sockets and real MCP clients over stdio and Streamable HTTP.

## Test against a real synth

Some tests change patches, tuning and performance state, so they only run when you point them at a **disposable** Surge XT instance on its own OSC ports. Use the standalone application, or build the command-line player:

```console
bash tests/build-surge-xt-cli.sh build/surge-xt
```

The script prints the path of the player. Start it with `--osc-in-port=48210 --osc-out-port=48211 --no-stdin`. Do not use the `surge-xt-cli` from the 1.3.4 installer: it runs OSC notes on two threads at once and exits at random under these tests. The script builds the same source with the [upstream fix](https://github.com/surge-synthesizer/surge/issues/7779).

Then run:

```console
SURGE_TEST_DISPOSABLE=1 SURGE_OSC_SEND_PORT=48210 SURGE_OSC_RECV_PORT=48211 uv run pytest tests/test_mcp_workflows.py
```

Add `SURGE_TEST_SURFACE=1` for the full parameter sweep and every recipe family. Add `SURGE_TEST_RENDER=1` to require a native surgepy render. [Verification notes](docs/verification/release-0.2.0.md) describe what each switch covers.

## Ground rules

The project rules live in [`AGENTS.md`](AGENTS.md). The short version:

- The server talks to Surge XT only through its documented OSC interface. Check an address against a live synth or the [OSC reference](docs/OSC.md) before you use it.
- A tool reports what Surge XT confirmed. If something can only be sent, the result says so.
- Every behavior change comes with a test that can fail, including one case that should be rejected.
- Update `CHANGELOG.md` for anything a user would notice.

## Recipes

Recipes live in [`src/surge_xt_mcp/recipes.py`](src/surge_xt_mcp/recipes.py). Write values in real units (Hz, seconds, cents, dB) and convert them with the helpers at the top of the file. Set everything the sound relies on, such as the filter type and unison voices, and give each step a reason a musician would recognize.

## Releases

Maintainers cut a release by updating the version in `pyproject.toml` and the `CHANGELOG.md` heading, then pushing a `v<version>` tag. The release workflow tests the built wheel, publishes it with checksums as a GitHub Release, and uploads the same files to PyPI through trusted publishing. No PyPI token is involved: PyPI trusts the `release.yml` workflow of this repository running in the `pypi` environment.
