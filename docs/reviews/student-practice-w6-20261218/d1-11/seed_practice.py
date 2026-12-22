"""D1.7 synthetic assignments, with a pinned private export only."""

import json
import os
import runpy
import sqlite3
from contextlib import closing


def seed(case, env, kind, root, old):
    if kind == "words":
        out = case.data / "due.json"
        case.run("probe", "--probe", str(old / "due.py"), "--out", str(out), timeout=60)
        assert json.loads(out.read_text())["due"]["due"] == 1
        return
    assert kind in ("reading", "listening")
    fixture = runpy.run_path(str(root / f"tests/desktop_{kind}_fixture.py"))
    target = case.tree / f"static/{kind}_tests" / (fixture["TEST"] + ".json")
    assert env.inside(target, case.tree) and not target.is_symlink()
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(fixture["paper"]()))
    if kind == "listening":
        # The unchanged grader requires the correction index even for an
        # unrelated paper. Supply schema-only synthetic rows for other IDs.
        corrections = case.tree / "data/cambridge_content_corrections/listening_answers.json"
        assert env.inside(corrections, case.tree) and not os.path.lexists(corrections)
        corrections.parent.mkdir(parents=True, exist_ok=True)
        counts = {"ielts4_test1": ["11"], "ielts6_test1": ["7", "19", "32"]}
        assert fixture["TEST"] not in counts
        corrections.write_text(
            json.dumps(
                {
                    "tests": {
                        k: {"questions": {i: {"answer": "unrelated"} for i in ids}}
                        for k, ids in counts.items()
                    }
                }
            )
        )
        audio = case.tree / "static/listening" / fixture["AUDIO"]
        assert env.inside(audio, case.tree) and not os.path.lexists(audio)
        audio.parent.mkdir(exist_ok=True)
        audio.write_bytes(fixture["tone"]())
    db = case.data / "app.sqlite"
    assert env.inside(db, case.data) and db.is_file() and not db.is_symlink()
    tasks = case.seed_manifest["pwa1"]["tasks"]["b"]
    with closing(sqlite3.connect(db)) as con:
        assert (
            con.execute(
                "UPDATE task SET question_ids=NULL WHERE id=?", (tasks["listening"]["id"],)
            ).rowcount
            == 1
        )
        for key, scope in (("reading", 2), ("reading_p1", None), ("reading_p3", 2)):
            assert (
                con.execute(
                    "UPDATE task SET reading_access_token=NULL, reading_passage_number=? WHERE id=?",
                    (scope, tasks[key]["id"]),
                ).rowcount
                == 1
            )
            if kind == "listening":
                fields = json.dumps({"listening_section_number": scope}) if scope else None
                assert (
                    con.execute(
                        "UPDATE task SET reading_test_id=NULL, reading_passage_number=NULL, grading_mode='image',"
                        "category='雅思-听力-整套',detail='合成听力作业',listening_resource_type='cambridge_test',"
                        "listening_exercise_id=?, listening_access_token=NULL,question_ids=? WHERE id=?",
                        (fixture["TEST"], fields, tasks[key]["id"]),
                    ).rowcount
                    == 1
                )
        con.commit()
