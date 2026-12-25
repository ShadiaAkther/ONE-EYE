"""Check Git's index and ignore rules without reading or printing private data."""

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DIRS = {"rounds", "captures", "participants", "results"}
IMAGE_SUFFIXES = ("_original.png", "_enhanced.png", "_eye.png")
SAMPLES = (
    "rounds/demo/entry_original.png",
    "rounds/demo/entry_enhanced.png",
    "rounds/demo/entry_eye.png",
    "rounds/demo/session.json",
    "captures/demo.png",
    "participants/demo.png",
    "Results/demo.png",
)


def private_path(path):
    parts = path.replace("\\", "/").casefold().split("/")
    return (
        bool(PRIVATE_DIRS.intersection(parts[:-1]))
        or parts[-1] == "session.json"
        or parts[-1].endswith(IMAGE_SUFFIXES)
    )


def git(*args):
    # Never print captured output, including filenames, when a command fails.
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True)


def main():
    examples = (*SAMPLES, "ROUNDS/new/file.bin", "export/demo_eye.png",
                "export/session.json")
    allowed = ("engine.py", "ci/check_privacy.py", "models/face_landmarker.task")
    if not all(map(private_path, examples)) or any(map(private_path, allowed)):
        print("FAIL: path detection failed the synthetic checks.")
        return 1
    print(f"PASS: {len(examples) + len(allowed)} synthetic path checks.")

    tracked = git("ls-files", "--cached", "-z")
    if tracked.returncode:
        print("FAIL: could not read the Git index. Run inside the ONE-EYE checkout.")
        return 2
    count = sum(private_path(os.fsdecode(p)) for p in tracked.stdout.split(b"\0") if p)
    if count:
        print(f"FAIL: {count} tracked path(s) match private capture or session rules.")
        print("Review your staged files locally. No filenames were logged.")
        return 1
    print("PASS: no tracked paths matched the participant data rules.")

    for sample in SAMPLES:
        if git("check-ignore", "--no-index", "-q", "--", sample).returncode:
            print("FAIL: a generated sample path is missing its ignore rule.")
            return 1
    print(f"PASS: Git ignored all {len(SAMPLES)} synthetic capture and session paths.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
