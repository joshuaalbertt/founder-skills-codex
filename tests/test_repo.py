import io
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import importlib.util
from _load import ROOT, SKILLS_DIR

NAMES = {"ask-josh", "founder-board", "founder-marketing", "founder-cfo", "founder-consumer", "founder-launch",
         "founder-pricing", "founder-offer", "founder-competitors", "founder-brand", "founder-ops", "founder-plan"}
spec = importlib.util.spec_from_file_location("installer", Path(ROOT)/"scripts"/"install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class Repo(unittest.TestCase):
    def test_skill_metadata_and_safety(self):
        all_paths = list(Path(SKILLS_DIR).glob("*/SKILL.md"))
        self.assertEqual({p.parent.name for p in all_paths}, NAMES)
        self.assertCountEqual(installer.NAMES, NAMES)
        for p in all_paths:
            text = p.read_text(encoding="utf-8")
            fm = text.split("---", 2)[1]
            self.assertIn("name: "+p.parent.name, fm)
            self.assertRegex(fm, r"description: .+")
            self.assertIn("Workspace and safety",text)
            self.assertNotIn("CLAUDE_SKILL_DIR",text)
            self.assertNotIn("subagent_type",text)
            self.assertIn("working directory", text)
            self.assertIn("founder/idea.md", text)
            metadata = (p.parent / "agents/openai.yaml").read_text(encoding="utf-8")
            self.assertIn("allow_implicit_invocation: false", metadata)
            description = re.search(r'^  short_description: "([^"]+)"$', metadata, re.M)
            self.assertIsNotNone(description, p.parent.name)
            self.assertTrue(25 <= len(description[1]) <= 64, p.parent.name)
            prompt = re.search(r'^  default_prompt: "([^"]+)"$', metadata, re.M)
            self.assertIsNotNone(prompt, p.parent.name)
            self.assertIn("$" + p.parent.name, prompt[1])

    def test_guidance_routes_and_readme_match_installer(self):
        guide = (Path(SKILLS_DIR) / "ask-josh/SKILL.md").read_text(encoding="utf-8")
        routes = re.findall(r"^- \$(\S+)", guide, re.M)
        self.assertCountEqual(routes, NAMES - {"ask-josh"})
        readme = (Path(ROOT) / "README.md").read_text(encoding="utf-8")
        self.assertCountEqual(re.findall(r"^\| \x60\$([a-z-]+)\x60 \|", readme, re.M), NAMES)

    def test_license_and_privacy(self):
        self.assertIn("Jake Schincariol", (Path(ROOT)/"LICENSE").read_text())
        self.assertIn("founder/", (Path(ROOT)/".gitignore").read_text())
        self.assertFalse((Path(ROOT)/".claude-plugin").exists())

    def test_installer_dry_run_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            t=Path(d)/"skills"
            self.assertCountEqual(installer.install(t), [t / name for name in NAMES])
            self.assertFalse(t.exists())
            t.mkdir()
            (t/"other-skill").mkdir()
            installer.install(t,True)
            self.assertEqual({p.name for p in t.iterdir()}, NAMES | {"other-skill"})
            for name in NAMES:
                self.assertTrue((t / name / "SKILL.md").is_file())
                self.assertTrue((t / name / "agents/openai.yaml").is_file())
            self.assertTrue((t/"founder-cfo"/"unit_economics.py").is_file())
            with self.assertRaises(FileExistsError):
                installer.install(t,True)

    def test_install_cli_user_and_project_scopes(self):
        with tempfile.TemporaryDirectory() as d, patch.object(Path, "home", return_value=Path(d)):
            project = Path(d) / "sample project"
            project.mkdir()
            for base, args in [(Path(d), ["--user"]), (project, ["--project", str(project)])]:
                target = base / ".agents/skills"
                preview = io.StringIO()
                with redirect_stdout(preview):
                    self.assertEqual(installer.main(args), 0)
                self.assertFalse(target.parent.exists())
                destinations = [Path(line) for line in preview.getvalue().splitlines()[1:]]
                self.assertCountEqual(destinations, [target / name for name in NAMES])
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(installer.main(args + ["--apply"]), 0)
                self.assertEqual({p.name for p in target.iterdir()}, NAMES)
                guide = target / "ask-josh/SKILL.md"
                guide.write_text("Keep this version", encoding="utf-8")
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(installer.main(args + ["--apply"]), 1)
                self.assertEqual(guide.read_text(encoding="utf-8"), "Keep this version")

    def test_installer_partial_conflict_does_not_copy(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            (t / "ask-josh").mkdir()
            with self.assertRaises(FileExistsError):
                installer.install(t, True)
            self.assertEqual({p.name for p in t.iterdir()},{"ask-josh"})


if __name__ == "__main__":
    unittest.main()
