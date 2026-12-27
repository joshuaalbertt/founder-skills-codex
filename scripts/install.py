#!/usr/bin/env python3
"""Explicit, non-overwriting installer for the Codex skills; no network."""
from pathlib import Path
import argparse
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
NAMES = ("ask-josh", "founder-board", "founder-competitors", "founder-consumer", "founder-pricing",
         "founder-offer", "founder-cfo", "founder-marketing", "founder-brand",
         "founder-ops", "founder-launch", "founder-plan")


def install(target, apply=False):
    target = Path(target).resolve()
    paths = [target / name for name in NAMES]
    srcs = [ROOT / "skills" / name for name in NAMES]
    for src in srcs:
        if not (src / "SKILL.md").is_file():
            raise ValueError("Missing skill: " + str(src))
        if any(x.is_symlink() for x in src.rglob("*")):
            raise ValueError("Unexpected symlink in source: " + str(src))
    conflicts = [p for p in paths if p.exists() or p.is_symlink()]
    if conflicts:
        raise FileExistsError("Refusing to overwrite existing skills: " + ", ".join(str(p) for p in conflicts))
    if apply:
        target.mkdir(parents=True, exist_ok=True)
        created = []
        try:
            for src, dst in zip(srcs, paths):
                dst.mkdir()  # exclusive creation before copying; do not delete another process's path
                created.append(dst)
                shutil.copytree(src, dst, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        except Exception:
            for dst in reversed(created):
                shutil.rmtree(dst)
            raise
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--user", action="store_true", help="install in ~/.agents/skills")
    group.add_argument("--project", type=Path, help="install in PROJECT/.agents/skills")
    parser.add_argument("--apply", action="store_true", help="actually copy; default is dry run")
    args = parser.parse_args(argv)
    if args.project and not args.project.is_dir():
        parser.error("project directory must already exist")
    base = Path.home() if args.user else args.project
    target = base / ".agents" / "skills"
    try:
        paths = install(target, args.apply)
    except (OSError, ValueError) as exc:
        print("Error: " + str(exc), file=sys.stderr)
        return 1
    print("Installed" if args.apply else "Dry run only. Add --apply to copy.")
    for path in paths:
        print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
