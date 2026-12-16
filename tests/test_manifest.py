"""The manifest names the integrations of Home Assistant the code uses, as hassfest asks."""

from __future__ import annotations

import json
from pathlib import Path

INTEGRATION = Path(__file__).parent.parent / "custom_components" / "home_dashboard"


def test_ffmpeg_is_set_up_before_the_dashboard():
    manifest = json.loads((INTEGRATION / "manifest.json").read_text("utf-8"))
    named = set(manifest["dependencies"]) | set(manifest["after_dependencies"])
    code = "\n".join(path.read_text("utf-8") for path in INTEGRATION.glob("*.py"))
    assert "homeassistant.components.ffmpeg" in code
    assert "ffmpeg" in named
