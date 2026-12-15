from pathlib import Path
import subprocess
import tempfile
import unittest

from mbd.git_state import inspect_checkout, verify_target, GitStateError


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.PIPE).decode().strip()


class GitStateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        git(self.root, "init", "--bare", "-b", "main", "remote.git")
        git(self.root, "clone", "remote.git", "author")
        self.author = self.root / "author"
        self.file = self.author / "csv.py"
        self.file.write_text("v1")
        git(self.author, "add", "csv.py")
        self.save()
        git(self.author, "push", "origin", "HEAD:main")
        git(self.root, "clone", "remote.git", "receiver")
        self.receiver = self.root / "receiver"
        self.sha = git(self.author, "rev-parse", "HEAD")

    def save(self):
        git(self.author, "-c", "user.name=Pilot", "-c", "user.email=pilot@example.test",
            "-c", "commit.gpgsign=false", "commit", "-m", "fixture")

    def test_unpublished_and_wrong_head(self):
        self.assertTrue(verify_target(self.receiver, self.sha)["ready"])
        self.file.write_text("v2")
        git(self.author, "add", "csv.py")
        self.save()
        target = git(self.author, "rev-parse", "HEAD")
        self.assertEqual(verify_target(self.receiver, target)["blockers"], ["missing_commit"])
        git(self.author, "push", "origin", "HEAD:main")
        git(self.receiver, "fetch", "origin")
        self.assertEqual(verify_target(self.receiver, target)["blockers"], ["wrong_head"])
        self.assertEqual(git(self.receiver, "rev-parse", "HEAD"), self.sha)
        git(self.receiver, "switch", "--detach", target)
        self.assertTrue(verify_target(self.receiver, target)["ready"])

    def test_all_local_changes_including_newline_in_filename(self):
        self.file.write_text("index")
        git(self.author, "add", "csv.py")
        self.file.write_text("worktree")
        (self.author / "odd\nname").write_text("required input")
        changes = inspect_checkout(self.author)["local_changes"]
        self.assertIn("MM csv.py", changes)
        self.assertIn("?? odd\nname", changes)
        result = verify_target(self.author, self.sha)
        self.assertEqual(result["blockers"], ["dirty_checkout"])
        self.assertEqual(self.file.read_text(), "worktree")
        self.assertEqual(git(self.author, "show", ":csv.py"), "index")

    def test_invalid_commit_and_unborn(self):
        with self.assertRaisesRegex(GitStateError, "invalid_commit"):
            verify_target(self.receiver, "HEAD")
        git(self.root, "init", "empty")
        with self.assertRaisesRegex(GitStateError, "missing_head"):
            inspect_checkout(self.root / "empty")
