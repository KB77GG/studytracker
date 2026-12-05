#!/usr/bin/env python3
"""Retire automatic task planning: switch every student off and cancel every learning
line and unpublished arrangement. Published tasks are untouched. Dry run by default.

  python scripts/retire_task_planner.py --actor <staff username>           # report only
  python scripts/retire_task_planner.py --actor <staff username> --apply   # write
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from flask import Flask  # noqa: E402

from config import Config  # noqa: E402
from models import User, db  # noqa: E402
from services.task_planner_retire import retire  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--actor", required=True, help="Staff username recorded on the events")
    parser.add_argument("--apply", action="store_true", help="Write the changes (default: report)")
    args = parser.parse_args()
    app = Flask("task_planner_retire")
    app.config.from_object(Config)
    db.init_app(app)
    with app.app_context():
        actor = User.query.filter_by(username=args.actor).first()
        if actor is None:
            print(json.dumps({"error": "找不到这个账号"}, ensure_ascii=False))
            return 2
        result = retire(actor.id, apply=args.apply)
        result["counts"] = {
            key: len(result[key]) for key in ("enabled_students", "series", "entries")
        }
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
