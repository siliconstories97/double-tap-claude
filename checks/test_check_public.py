"""Tests for check_public.py. The fake secrets are glued together from pieces,
so that they don't look like secrets in this file."""
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_public as c  # noqa: E402

SCRIPT = os.path.abspath(c.__file__)
FAKES = {
    "GitHub token": "ghp" + "_" + "a1B2" * 9,
    "AI key": "sk" + "-ant-" + "x9" * 15,
    "private key": "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
    "password": "pass" + "word = 'hunter22'",
    "email": "someone" + "@" + "example.com",
    "IP address": "192.168" + ".1.20",
    "Bluetooth address": ":".join(["A1", "B2", "C3", "D4", "E5", "F6"]),
    "Bluetooth path": "dev_" + "_".join(["A1", "B2", "C3", "D4", "E5", "F6"]),
    "home folder": "/home" + "/someone/file",
}


def png(width, height, extra=b""):
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(
            ">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
            + extra + chunk(b"IEND", b""))


class Files(unittest.TestCase):
    def test_finds_each_kind_without_printing_it(self):
        for kind, fake in FAKES.items():
            with self.subTest(kind):
                found = c.check_file("a.py", f"x\n{fake}\n".encode(), c.compiled())
                self.assertTrue(found)
                self.assertNotIn(fake, " ".join(found))

    def test_normal_text_passes(self):
        text = b"python3 1.2.3 at 12:30:45, noreply@github.com, ~/projects, 127.0.0.1, tool==1.7.12.25\n"
        self.assertEqual(c.check_file("a.py", text, c.compiled()), [])

    def test_secret_files_and_unreadable_files(self):
        self.assertTrue(c.check_file(".env", b"A=1", c.compiled()))
        self.assertTrue(c.check_file("a.bin", b"\xff\xfe\x00", c.compiled()))

    def test_pictures(self):
        self.assertEqual(c.check_file("a.png", png(70, 30), c.compiled()), [])
        self.assertTrue(c.check_file("a.png", png(1920, 1080), c.compiled()))
        hidden = struct.pack(">I", 2) + b"tEXthi" + b"0000"
        self.assertTrue(c.check_file("a.png", png(70, 30, hidden), c.compiled()))


class Push(unittest.TestCase):
    def test_hook_stops_a_secret_that_was_deleted_again(self):
        with tempfile.TemporaryDirectory() as folder:
            def git(*words, email="1+a@users.noreply.github.com"):
                return subprocess.run(
                    ["git", "-c", "user.name=a", "-c", f"user.email={email}",
                     "-c", "core.hooksPath=/dev/null", *words],
                    cwd=folder, check=True, capture_output=True, text=True).stdout.strip()

            def push():
                head = git("rev-parse", "HEAD")
                return subprocess.run(
                    [sys.executable, SCRIPT, "--push"], cwd=folder, text=True, capture_output=True,
                    input=f"refs/heads/main {head} refs/heads/main {'0' * 40}\n").returncode

            def save(text):
                with open(os.path.join(folder, "a.txt"), "w") as f:
                    f.write(text)
                git("add", "a.txt")

            git("init", "-q", "-b", "main")
            save("hello")
            git("commit", "-qm", "one")
            self.assertEqual(push(), 0)
            save(FAKES["GitHub token"])
            git("commit", "-qm", "two")
            save("hello")
            git("commit", "-qm", "three")
            self.assertEqual(push(), 1)
            git("reset", "-q", "--hard", "HEAD~2")
            save("new")
            git("commit", "-qm", "four", email="someone" + "@" + "example.com")
            self.assertEqual(push(), 1)


if __name__ == "__main__":
    unittest.main()
