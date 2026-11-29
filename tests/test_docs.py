"""Published instructions must describe the code that ships with them."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

from surge_xt_mcp import __version__, recipes, server

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf8")
LAUNCH = ["surge-xt-mcp"]  # uvx fetches the package of this name from PyPI


def _section(heading: str) -> str:
    start = README.index(f"\n## {heading}")
    end = README.find("\n## ", start + 1)
    return README[start : end if end != -1 else None]


async def test_readme_lists_exactly_the_registered_tools() -> None:
    listed = await server.mcp.list_tools()
    registered = {tool.name for tool in listed}
    reading = [tool for tool in listed if tool.annotations and tool.annotations.readOnlyHint]
    tools = _section("Tools")
    assert f"the {len(reading)} tools that only read" in tools
    assert f"## Tools ({len(registered)})" in tools
    table = "\n".join(line for line in tools.splitlines() if line.startswith("|"))
    assert set(re.findall(r"`([a-z_]+)`", table)) == registered
    prompts = {prompt.name for prompt in await server.mcp.list_prompts()}
    resources = {str(resource.uri) for resource in await server.mcp.list_resources()}
    for name in prompts | resources:
        assert f"`{name}`" in README, name


def test_install_instructions_use_the_published_package() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))["project"]
    assert project["name"] == "surge-xt-mcp" and project["scripts"] == {
        "surge-xt-mcp": "surge_xt_mcp.server:main"
    }
    # uvx runs the executable named like the package, so the README needs no version or URL.
    assert README.count("uvx surge-xt-mcp") >= 6
    assert "releases/download" not in README and "--from" not in README
    assert f"## [{__version__}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf8")
    assert project["version"] == __version__ and project["license"] == "MIT"
    assert (ROOT / "LICENSE").read_text(encoding="utf8").startswith("MIT License\n")


@pytest.mark.parametrize(
    ("name", "servers"),
    [
        ("claude_desktop_config.json", "mcpServers"),
        ("cursor_mcp.json", "mcpServers"),
        ("vscode_mcp.json", "servers"),
    ],
)
def test_example_configs_launch_the_release(name: str, servers: str) -> None:
    entry = json.loads((ROOT / "examples" / name).read_text(encoding="utf8"))[servers]["surge-xt"]
    assert entry["command"] == "uvx" and entry["args"] == LAUNCH


def test_readme_config_blocks_are_valid_and_launch_the_release() -> None:
    blocks = re.findall(r"```(\w+)\n(.*?)```", README, re.DOTALL)
    launches = 0
    for language, body in blocks:
        if language == "json":
            json.loads(body)
        elif language == "toml":
            tomllib.loads(body)
        if "uvx" in body:
            assert "surge-xt-mcp" in body and "--from" not in body, body
            launches += 1
    assert launches >= 14


def test_documented_settings_match_the_code() -> None:
    source = "".join(
        (ROOT / "src" / "surge_xt_mcp" / name).read_text(encoding="utf8")
        for name in ("config.py", "patches.py")
    )
    variables = set(re.findall(r'"((?:SURGE|MCP)_[A-Z_]+)"', source))
    assert len(variables) >= 12
    example = (ROOT / ".env.example").read_text(encoding="utf8")
    configuration = _section("Configuration")
    for variable in variables:
        assert variable in configuration, variable
        assert variable in example, variable
    for flag in ("--version", "--doctor", "--transport", "--osc-host", "--osc-send-port"):
        assert flag in configuration, flag


def test_workflow_figure_shows_a_real_recipe() -> None:
    figure = (ROOT / "assets" / "workflow.svg").read_text(encoding="utf8")
    recipe = recipes.design_sound("wide evolving pad with reverb")
    assert f"{len(recipe.steps)} of {len(recipe.steps)} steps confirmed" in figure
    reasons = " ".join(step.reason for step in recipe.steps)
    for shown in (
        "7 unison voices",
        "24 cents of detune",
        "Cutoff 900 Hz",
        "Attack 0.7 s",
        "Release 3 s",
    ):
        assert shown in figure and shown in reasons, shown
    assert [m.source for m in recipe.modulations] == ["vlfo_1"]
    assert any(s.address == "/param/fx/a/4/type" and s.value == 11 for s in recipe.steps)


def test_package_description_works_outside_the_repository() -> None:
    """PyPI shows the description without the repository, so nothing in it may be relative."""
    from importlib.metadata import metadata

    packaged = metadata("surge-xt-mcp")
    description = str(packaged.get("Description") or packaged.get_payload())
    assert len(description) > 5000
    assert not re.findall(r"\]\((?!https?://|#)[^)]+\)", description)
    assert not re.findall(r'(?:href|src)="(?!https?://|#)[^"]+"', description)
    tag = f"RandyNorthrup/surge-xt-mcp/v{__version__}/assets/banner.svg"
    assert f'src="https://raw.githubusercontent.com/{tag}"' in description
    assert f"surge-xt-mcp/blob/v{__version__}/docs/OSC.md" in description
    assert 'href="#quick-start"' in description
    # The README in the repository keeps relative paths, which GitHub resolves per branch.
    assert 'src="assets/banner.svg"' in README and "](docs/OSC.md)" in README
