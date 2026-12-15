import os
import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Migration Windows")
class MigrationTests(unittest.TestCase):
    def test_classic_files_in_temporary_directory(self):
        folder = Path(tempfile.gettempdir()) / str(uuid.uuid4())
        folder.mkdir()
        try:
            subprocess.run(
                ["cmd.exe", "/d", "/c", "migration.bat", "-Simulation"],
                cwd=ROOT, env=dict(os.environ, TEMP=str(folder), TMP=str(folder)),
                check=True, timeout=30, stdout=subprocess.PIPE,
            )
            target, = folder.glob("ralf-test-*")
            files = {path.relative_to(target).as_posix()
                     for path in target.rglob("*") if path.is_file()}
            self.assertEqual(files, {
                "code.py", "intelligence.py", "settings.py", "settings.toml",
                "utils.py", "servo.py", "available_musics.py", "lib/wumons/__init__.py",
            })
            for name in files:
                self.assertEqual((target / name).read_bytes(), (ROOT / name).read_bytes())
        finally:
            shutil.rmtree(folder)
