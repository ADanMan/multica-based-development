import json
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PluginPackage(unittest.TestCase):
    def test_marketplaces_install_same_version(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text())
        for client, index in (("codex", ".agents/plugins"), ("claude", ".claude-plugin")):
            with self.subTest(client=client):
                catalog = json.loads((ROOT / index / "marketplace.json").read_text())
                self.assertEqual(catalog["name"], "mbd-tools")
                entry, = catalog["plugins"]
                source = entry["source"]
                path = source if client == "claude" else source["path"]
                manifest = ROOT / path / f".{client}-plugin" / "plugin.json"
                plugin = json.loads(manifest.read_text())
                self.assertEqual(entry["name"], plugin["name"])
                self.assertEqual(plugin["version"], project["project"]["version"])
                self.assertEqual(manifest.parent.parent.resolve(), ROOT / "plugins/mbd")

    def test_installed_skills_and_wheel_agree(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text())
        files = data["tool"]["setuptools"]["data-files"]
        skills = ROOT / "plugins/mbd/skills"
        self.assertEqual({p.name for p in skills.iterdir() if p.is_dir()},
                         {"mbd", "handoff", "mbd-brainstorming", "mbd-writing-plans",
                          "mbd-verification-before-completion"})
        for path in skills.glob("*/SKILL.md"):
            name = path.parent.name
            self.assertIn(f"name: {name}\n", path.read_text())
            self.assertEqual(files[f"share/multica-based-development/skills/{name}"],
                             [str(path.relative_to(ROOT))])

    def test_opencode_command_is_in_package(self):
        data = tomllib.loads((ROOT / "pyproject.toml").read_text())
        files = data["tool"]["setuptools"]["data-files"]
        command, = files["share/multica-based-development/opencode"]
        self.assertEqual(command, ".opencode/commands/mbd.md")
        text = (ROOT / command).read_text()
        skill = (ROOT / "plugins/mbd/skills/mbd/SKILL.md").read_text()
        self.assertEqual(text.count("$ARGUMENTS"), 1)
        self.assertNotIn("mbd --issue $ARGUMENTS", text)
        self.assertEqual(text.split("## Workflow")[1], skill.split("## Workflow")[1])
        for route in ("mbd new", "mbd --issue ID brief", "mbd --issue ID note",
                      "mbd --issue ID share-report", "--checks", "--blockers", "--next"):
            self.assertIn(route, text)
