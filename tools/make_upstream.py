"""
Build the layout of a music-assistant/server pull request from this repository.

Writes ``upstream/`` holding ``music_assistant/providers/govee_lights_sync/`` and
``tests/providers/govee_lights_sync/``, ready to copy into a checkout of the server's dev branch.
This repository stays the source of truth: run it again after any change to the plugin.

    python tools/make_upstream.py [--no-format]

The server lints with ruff at line length 100 and sorts imports with ``music_assistant`` as
first party, so the output is run through ``ruff format`` and the import sorter when ruff is
installed. The source here keeps line length 120.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "upstream"
PKG = "govee_lights_sync"
TARGET_PKG = f"music_assistant.providers.{PKG}"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")
CODEOWNER = "@amenne5"
DOCS_URL = "https://music-assistant.io/plugins/govee-lights-sync/"

# The server targets its own dev branch, so the compatibility shims for older releases go.
SPECTRUM_SHIM = (
    "# The spectrum request model was renamed between aiosendspin releases; accept both.\n"
    '_SpectrumRequest = getattr(_viz, "VisualizerSpectrum", None) or _viz.ClientHelloVisualizerSpectrum\n'
)
LAZY_IMPORT = (
    "    # imported here so the package (and its tests) load without a Music Assistant install\n"
    "    from music_assistant.helpers.util import import_module_in_thread  # noqa: PLC0415\n\n"
)


def replace_once(path: Path, old: str, new: str) -> None:
    """Replace ``old`` by ``new`` in a file, failing loudly when the source has moved on."""
    text = path.read_text()
    if old not in text:
        raise SystemExit(f"{path}: expected text not found, update tools/make_upstream.py:\n{old}")
    path.write_text(text.replace(old, new, 1))


def adapt_provider(provider_dir: Path) -> None:
    """Apply the changes that only make sense inside the server."""
    bridge = provider_dir / "bridge.py"
    replace_once(bridge, SPECTRUM_SHIM, "")
    replace_once(bridge, "from aiosendspin.models import visualizer as _viz\n", "")
    replace_once(bridge, "    VisualizerStatePayload,\n)", "    VisualizerSpectrum,\n    VisualizerStatePayload,\n)")
    replace_once(bridge, "spectrum=_SpectrumRequest(", "spectrum=VisualizerSpectrum(")

    init = provider_dir / "__init__.py"
    replace_once(init, LAZY_IMPORT, "")
    replace_once(
        init,
        "from typing import TYPE_CHECKING, cast\n",
        "from typing import TYPE_CHECKING, cast\n\nfrom music_assistant.helpers.util import import_module_in_thread\n",
    )

    manifest_path = provider_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["codeowners"] = [CODEOWNER]
    manifest["documentation"] = DOCS_URL
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")


def adapt_tests(tests_dir: Path) -> None:
    """Move the tests to the server's package path and give them a package of their own."""
    (tests_dir / "__init__.py").write_text('"""Tests for the Govee Lights Sync provider."""\n')
    for path in tests_dir.rglob("*.py"):
        text = path.read_text()
        text = re.sub(rf"\bfrom {PKG}\b", f"from {TARGET_PKG}", text)
        text = re.sub(rf"\bimport {PKG}\b", f"import {TARGET_PKG}", text)
        path.write_text(text)


def run_ruff(*args: str) -> None:
    """Run ruff on the output with the server's settings, when ruff is installed."""
    config = ROOT / "tools" / "mass-ruff" / "pyproject.toml"
    cmd = [sys.executable, "-m", "ruff", *args[:1], "--config", str(config), *args[1:], str(OUT)]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)  # noqa: S603
    if "No module named ruff" in result.stderr:
        print("ruff is not installed: skipped", args[0])  # noqa: T201
        return
    print(result.stdout + result.stderr, end="")  # noqa: T201


def main() -> None:
    """Copy the plugin and its tests into the server layout."""
    if OUT.exists():
        shutil.rmtree(OUT)
    provider_dir = OUT / "music_assistant" / "providers" / PKG
    shutil.copytree(ROOT / PKG, provider_dir, ignore=IGNORE)
    tests_dir = OUT / "tests" / "providers" / PKG
    shutil.copytree(ROOT / "tests", tests_dir, ignore=IGNORE)
    adapt_provider(provider_dir)
    adapt_tests(tests_dir)
    if "--no-format" not in sys.argv:
        run_ruff("check", "--fix", "--fixable", "I001")
        run_ruff("format")
        run_ruff("check", "--fix", "--fixable", "I001")
    print(f"Wrote {OUT}")  # noqa: T201


if __name__ == "__main__":
    main()
