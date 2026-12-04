import json
import posixpath
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.build_skill_packages import LINK, build


class SkillPackageTests(unittest.TestCase):
    def test_all_launchers_resume_the_same_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "target project"
            project.mkdir()
            expected_action = None
            for target in ("codex", "claude", "skill"):
                with self.subTest(target=target):
                    package_path = build(target, root)
                    destination = root / target
                    with ZipFile(package_path) as package:
                        self.check_package_links(package)
                        package.extractall(destination)
                    runner, = destination.rglob("run_kiwi.py")
                    command = [sys.executable, str(runner), "--project", str(project)]
                    if expected_action is None:
                        subprocess.run(
                            [*command, "start", "--intent-file", "-"],
                            input="Keep — this exact intent.\n", text=True,
                            capture_output=True, check=True, cwd=root,
                        )
                    result = subprocess.run(
                        [*command, "next"], text=True, capture_output=True, check=True, cwd=root,
                    )
                    action = json.loads(result.stdout)
                    self.assertEqual(action["skill"], "kiwi-clarify")
                    if expected_action is None:
                        expected_action = action["id"]
                    self.assertEqual(action["id"], expected_action)

            self.assertIn(
                "Keep — this exact intent.",
                (project / ".kiwi/context/inputs.md").read_text(encoding="utf-8"),
            )

    def check_package_links(self, package):
        names = package.namelist()
        self.assertEqual(len(names), len(set(names)))
        for source in names:
            if not source.endswith(".md") or source.endswith("/README.md"):
                continue
            for link, _ in LINK.findall(package.read(source).decode("utf-8")):
                with self.subTest(source=source, link=link):
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(source), link))
                    self.assertIn(resolved, names)
