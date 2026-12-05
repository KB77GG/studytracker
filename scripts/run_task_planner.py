#!/usr/bin/env python3
"""Automatic task planning is retired (user decision, 2026-12-05).

The server timer `studytracker-task-planner.timer` may still call this script until it
is disabled (`systemctl disable --now studytracker-task-planner.timer`). It publishes
nothing and touches no data. Leftover lines and arrangements are cancelled once with
scripts/retire_task_planner.py.
"""

from __future__ import annotations

import json


def main():
    print(json.dumps({"retired": True, "published": 0, "failed": 0}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
