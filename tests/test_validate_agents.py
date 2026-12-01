import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_agents as va  # noqa: E402

GOOD = """---
name: sample-agent
description: Does a thing. Use when the thing needs doing.
tools: Read, Grep, Bash(git diff:*)
model: sonnet
color: blue
---

""" + ("You are a careful agent. " * 20)


class ParseTests(unittest.TestCase):
    def test_parses_scalars_and_body(self):
        meta, body = va.parse_frontmatter(GOOD)
        self.assertEqual(meta["name"], "sample-agent")
        self.assertEqual(meta["model"], "sonnet")
        self.assertIn("careful agent", body)

    def test_parses_yaml_list(self):
        meta, _ = va.parse_frontmatter("---\nname: x\ntools:\n  - Read\n  - 'Grep'\n---\nbody")
        self.assertEqual(meta["tools"], ["Read", "Grep"])

    def test_rejects_missing_frontmatter(self):
        with self.assertRaises(ValueError):
            va.parse_frontmatter("no frontmatter here")

    def test_rejects_unclosed_frontmatter(self):
        with self.assertRaises(ValueError):
            va.parse_frontmatter("---\nname: x\n")

    def test_rejects_duplicate_keys(self):
        with self.assertRaises(ValueError):
            va.parse_frontmatter("---\nname: a\nname: b\n---\n")

    def test_tool_base_strips_arguments(self):
        self.assertEqual(va.tool_base("Bash(git diff:*)"), "Bash")
        self.assertEqual(va.split_tools("Read, Grep ,Glob"), ["Read", "Grep", "Glob"])


class ValidateTests(unittest.TestCase):
    def write(self, directory: Path, name: str, text: str) -> Path:
        path = directory / f"{name}.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_good_file_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = va.validate_file(self.write(Path(tmp), "sample-agent", GOOD))
            self.assertTrue(res.ok, res.errors)
            self.assertEqual(res.warnings, [])

    def test_bad_name_model_color(self):
        bad = GOOD.replace("name: sample-agent", "name: Sample_Agent") \
                  .replace("model: sonnet", "model: gpt") \
                  .replace("color: blue", "color: teal")
        with tempfile.TemporaryDirectory() as tmp:
            res = va.validate_file(self.write(Path(tmp), "sample-agent", bad))
            joined = " ".join(res.errors)
            self.assertIn("lowercase", joined)
            self.assertIn("model", joined)
            self.assertIn("color", joined)

    def test_missing_description_and_short_body(self):
        text = "---\nname: tiny\n---\nToo short."
        with tempfile.TemporaryDirectory() as tmp:
            res = va.validate_file(self.write(Path(tmp), "tiny", text))
            self.assertIn("missing required field: description", res.errors)
            self.assertTrue(any("shorter" in e for e in res.errors))

    def test_unknown_tool_is_warning(self):
        text = GOOD.replace("tools: Read, Grep, Bash(git diff:*)", "tools: Read, Teleport, mcp__github__*")
        with tempfile.TemporaryDirectory() as tmp:
            res = va.validate_file(self.write(Path(tmp), "sample-agent", text))
            self.assertTrue(res.ok)
            self.assertEqual(len(res.warnings), 1)
            self.assertIn("Teleport", res.warnings[0])

    def test_duplicate_names_in_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.write(Path(tmp), "sample-agent", GOOD)
            self.write(Path(tmp), "copy", GOOD)
            results = va.validate_dir(Path(tmp))
            self.assertTrue(any("duplicate name" in e for r in results for e in r.errors))


class RepositoryAgentsTests(unittest.TestCase):
    def test_all_shipped_agents_are_valid(self):
        results = va.validate_dir(ROOT / "agents")
        self.assertGreaterEqual(len(results), 20)
        problems = {str(r.path.name): r.errors + r.warnings for r in results if r.errors or r.warnings}
        self.assertEqual(problems, {})


if __name__ == "__main__":
    unittest.main()
