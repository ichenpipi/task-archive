#!/usr/bin/env python3
"""
Thin forwarding entrypoint for the task-archive plugin CLI.

Delegates to ../skills/task-archive/scripts/task_archive.py so callers using either
the plugin-root shorthand path or the canonical standalone skill path succeed without
duplicating implementation logic.
"""

from __future__ import annotations

from pathlib import Path
import runpy
import sys


# Canonical standalone CLI script located under skills/task-archive/scripts/
TARGET_SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "task-archive"
    / "scripts"
    / "task_archive.py"
)


def main() -> int:
    """
    Executes the canonical task_archive.py script with the current process arguments.

    :returns: Exit code propagated from the target CLI script
    """

    if not TARGET_SCRIPT.is_file():
        sys.stderr.write(
            f"[task-archive][scripts/task_archive] main() > Target CLI script not found. "
            f'Path: "{TARGET_SCRIPT}"\n'
        )
        return 1

    sys.argv[0] = str(TARGET_SCRIPT)
    try:
        runpy.run_path(str(TARGET_SCRIPT), run_name="__main__")
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return exc.code

        return 0 if exc.code is None else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
