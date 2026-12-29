"""Protect the dependencies required by the website's type-check command."""

import json
from pathlib import Path


WEBSITE = Path(__file__).resolve().parents[1] / "website"


def test_website_check_has_locked_dev_dependencies():
    manifest = json.loads((WEBSITE / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((WEBSITE / "package-lock.json").read_text(encoding="utf-8"))
    root = lock["packages"][""]
    for name in ("@astrojs/check", "typescript"):
        assert name in manifest["devDependencies"], f"{name} is required by astro check"
        assert root["devDependencies"][name] == manifest["devDependencies"][name]
        assert lock["packages"][f"node_modules/{name}"]["version"]
