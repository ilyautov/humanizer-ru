"""Optional skill routes must survive source and ZIP installation."""

from pathlib import Path
import tempfile
import unittest
import zipfile

from install_smoke import REQUIRED_FILES, SKILL_REL, validate_skill_surface, validate_zip
from build_release_zip import build_release_zip


class SkillSurfaceTests(unittest.TestCase):
    def test_missing_references_fail_source_and_zip_validation(self):
        missing = {"references/audit.md", "references/profile.md", "references/notes.md"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skill"
            archive_path = Path(tmp) / "skill.zip"
            root.mkdir()
            with zipfile.ZipFile(archive_path, "w") as archive:
                for name in REQUIRED_FILES:
                    if name in missing:
                        continue
                    file = root / name
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_text("fixture", encoding="utf-8")
                    archive.writestr("humanizer-ru/" + name, "fixture")
            for errors in (validate_skill_surface(root), validate_zip(archive_path)):
                for name in missing:
                    self.assertTrue(any(name in e for e in errors), name)

    def test_personal_profile_is_excluded_from_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / SKILL_REL
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text("Public file", encoding="utf-8")
            (folder / "humanizer-profile.md").write_text("Private sample", encoding="utf-8")
            path = root / "skill.zip"
            build_release_zip(root, path)
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(archive.namelist(), ["humanizer-ru/SKILL.md"])

    def test_installed_routes_link_to_instructions_without_a_personal_profile(self):
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skill.zip"
            build_release_zip(repo, path)
            with zipfile.ZipFile(path) as archive:
                self.assertFalse(any(Path(f).name == "humanizer-profile.md" for f in archive.namelist()))
                skill = archive.read("humanizer-ru/SKILL.md").decode("utf-8")
                for cmd, ref in (("profile", "profile"), ("from-notes", "notes")):
                    route = f"references/{ref}.md"
                    self.assertIn(f"]({route})", skill)
                    self.assertIn(route, (repo / "commands" / f"{cmd}.md").read_text(encoding="utf-8"))
                    self.assertEqual(archive.read(f"humanizer-ru/{route}"), (repo / SKILL_REL / route).read_bytes())


if __name__ == "__main__":
    unittest.main()
