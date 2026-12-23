#!/usr/bin/env python3
"""Stop private information from going into this public repository.

It looks for: secret files (.env, SSH keys), private keys, access tokens and
API keys, passwords written in code, email addresses, IP addresses, Bluetooth
or network hardware addresses, home folder paths, your own username and
computer name, pictures big enough to be a screenshot or with hidden details
(such as a location), and files it can't read.

It never prints what it found, only where, because GitHub's logs are public.
A made-up example can be allowed by ending its line with "public-check: allow".
No check finds everything, so still read a change before you publish it.

  python3 checks/check_public.py             check the files in this folder
  python3 checks/check_public.py --history   check every version of every file
  python3 checks/check_public.py --push      used by the pre-push hook
"""
import getpass
import os
import re
import socket
import struct
import subprocess
import sys

ALLOW = "public-check: allow"
MAX_PICTURE = 200  # pixels; the button pictures are far smaller
NO_COMMIT = re.compile(r"^0+$")

SECRET_FILE = re.compile(
    r"(^|/)(\.env(\..*)?|\.netrc|id_(rsa|dsa|ecdsa|ed25519)|.*\.(pem|key|p12|pfx|kdbx))$")

PATTERNS = [
    ("a private key", r"-----BEGIN [A-Z ]*PRIVATE KEY"),
    ("a GitHub token", r"\b(gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{40,})"),
    ("an AI service key", r"\bsk-[A-Za-z0-9_-]{20,}"),
    ("an AWS key", r"\b(AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("a Google key", r"\bAIza[\w-]{35}"),
    ("a Slack token", r"\bxox[abposr]-[A-Za-z0-9-]{10,}"),
    ("a password or key in the code",
     r"(?i)(pass(word|wd)?|secret|token|api_?key)[\"']?\s*[:=]\s*[\"'][^\"'\s]{6,}[\"']"),
    ("an email address",
     r"(?i)\b(?!noreply@|[\w.+-]+@users\.noreply\.github\.com)"
     r"[\w.%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.(?!service\b|socket\b|path\b)[a-z]{2,}\b"),
    ("an IP address", r"(?<!==)\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}"
                      r"(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"),
    ("a Bluetooth or network hardware address",
     r"(?i)(?<![0-9a-f])[0-9a-f]{2}([:_-])[0-9a-f]{2}(\1[0-9a-f]{2}){4}(?![0-9a-f])"),
    ("a home folder path", r"/(home|Users)/[A-Za-z0-9._-]+"),
]


def own_names():
    """This computer's username and name. Skipped on GitHub's computers."""
    if os.environ.get("CI"):
        return []
    common = {"pi", "root", "user", "admin", "localhost", "raspberrypi", "raspberry"}
    names = {getpass.getuser(), socket.gethostname().split(".")[0]}
    return [n for n in names if len(n) > 2 and n.lower() not in common]


def compiled():
    names = [("your username or computer name", r"(?i)\b" + re.escape(n) + r"\b")
             for n in own_names()]
    return [(what, re.compile(pattern)) for what, pattern in PATTERNS + names]


def check_text(where, text, patterns):
    problems = []
    for number, line in enumerate(text.splitlines(), 1):
        if ALLOW not in line:
            problems += [f"{where}, line {number}: looks like {what}"
                         for what, pattern in patterns if pattern.search(line)]
    return problems


def check_png(where, data):
    problems = []
    width, height = struct.unpack(">II", data[16:24])
    if max(width, height) > MAX_PICTURE:
        problems.append(f"{where}: a {width}x{height} picture could be a screenshot")
    at = 8
    while at + 8 <= len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        if kind in (b"tEXt", b"zTXt", b"iTXt", b"eXIf"):
            problems.append(f"{where}: the picture has hidden details in it")
        at += size + 12
    if at != len(data):
        problems.append(f"{where}: the picture has extra data after its end")
    return problems


def check_file(name, data, patterns, where=None):
    where = where or name
    problems = check_text(f"{where} (its name)", name, patterns)
    if SECRET_FILE.search(name):
        problems.append(f"{where}: this kind of file usually holds secrets")
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) > 24:
        return problems + check_png(where, data)
    try:
        return problems + check_text(where, data.decode("utf-8"), patterns)
    except UnicodeDecodeError:
        return problems + [f"{where}: can't be read as text, so it can't be checked"]


def git(*words):
    return subprocess.run(["git", *words], capture_output=True, check=True).stdout


def check_folder(patterns):
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    problems = []
    for name in filter(None, names.decode().split("\0")):
        if os.path.isfile(name):
            with open(name, "rb") as f:
                problems += check_file(name, f.read(), patterns)
    return problems


def check_commits(commits, patterns, check_author):
    """Check everything each commit adds. A secret stays in the history even
    if a later commit deletes it, so every commit counts."""
    problems = []
    for commit in commits:
        short = commit[:8]
        message = git("show", "-s", "--format=%B", commit).decode("utf-8", "replace")
        problems += check_text(f"commit {short} (its message)", message, patterns)
        if check_author:
            for email in set(git("show", "-s", "--format=%ae%n%ce", commit).decode().split()):
                if "noreply" not in email:
                    problems.append(f"commit {short}: would publish the author's real email")
        changed = git("diff-tree", "--root", "-m", "-r", "-z", "--no-commit-id",
                      "--name-only", "--diff-filter=d", commit)
        for name in sorted(set(filter(None, changed.decode().split("\0")))):
            data = git("cat-file", "blob", f"{commit}:{name}")
            problems += check_file(name, data, patterns, f"commit {short}, {name}")
    return problems


def commits_being_pushed(lines):
    """Git gives the hook lines of: local name, local commit, remote name, remote commit."""
    commits = []
    for line in lines:
        _, local, _, _ = line.split()
        if not NO_COMMIT.match(local):
            commits += git("rev-list", local, "--not", "--remotes").decode().split()
    return list(dict.fromkeys(commits))


def main(arguments):
    os.chdir(git("rev-parse", "--show-toplevel").decode().strip())
    patterns = compiled()
    if "--push" in arguments:
        problems = check_commits(commits_being_pushed(sys.stdin), patterns, True)
    elif "--history" in arguments:
        problems = check_commits(git("rev-list", "HEAD").decode().split(), patterns, False)
    else:
        problems = check_folder(patterns)
    for problem in problems:
        print("STOP:", problem)
    print(f"Public check: {len(problems)} problem(s) found.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
