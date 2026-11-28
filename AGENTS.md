# Agent instructions — Surge XT MCP

Canonical project rules live here. Other tool adapters (`CLAUDE.md`, Copilot, Cursor) point here instead of copying policy.

## Contract

- Product contract: `PROJECT_BRIEF.md`. Delivery plan and evidence: `PLAN.md`. Never contradict them silently; update the brief when scope changes.
- This server controls Surge XT **only** through documented OSC (see `docs/OSC.md`). Surge XT source is the authority for addresses; never invent an OSC address without marking it as a curated mapping with the raw-address escape hatch.
- No silent success: OSC sends pair with readback guidance; unavailable capabilities (surgepy rendering) report why and how to enable them. No fake audio, no mock production data.

## Workflow

1. **Scan → reuse → create.** Search existing modules (`catalog`, `patches`, `recipes`, `osc_client`, `render`) before adding code. Extend the canonical module; do not add parallel helpers.
2. Every behavior change ships with a test that can fail: include one negative case (bad note, unknown parameter, out-of-range value, no-reply timeout).
3. Run the gates before claiming done: `uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run mypy`.
4. Update `CHANGELOG.md` for user-visible changes and `README.md` only with commands you actually ran.
5. Secrets never enter the repo; config comes from environment (see `.env.example`).

## Code standards

- Python 3.11+, full type annotations (mypy strict), ruff-clean, named constants instead of unexplained literals, US English in prose and comments.
- Tool results are structured dicts. Expected failures return `ok: false` with an actionable message; do not raise for user errors.
