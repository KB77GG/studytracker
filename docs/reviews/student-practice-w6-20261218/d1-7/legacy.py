"""Generate synthetic catalog examples for pre-existing regression tests."""

import ast
import json
import os
import runpy
from pathlib import Path


def seed(work):
    assert work.resolve().is_relative_to(Path(os.environ["TMPDIR"]).resolve().parent)
    runpy.run_path(str(work / "tests/desktop_exam_fixture.py"))["corrections"](work)
    script = work / "tests/test_practice_c1_legacy_contract_app.py"
    targets = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse(script.read_text()).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in ("R_KEY", "L_KEY")
    }
    r = targets["R_KEY"]
    listening = {i: v for ids, v in targets["L_KEY"].items() for i in ids}
    specimens = {}
    for kind, folder, key, bounds, base, answers, suffix in [
        ("listening", "sections", "section", [0, 10, 20, 30, 40], 1070, listening, ""),
        ("reading", "passages", "passage", [0, 13, 26, 40], 1262, r, "_reading"),
    ]:
        doc = runpy.run_path(str(work / f"tests/desktop_{kind}_fixture.py"))["paper"]()
        doc.update(id="ielts10_test1" + suffix, book=10, test=1)
        for i, u in enumerate(doc[folder], 1):
            u[key] = i
            u.pop("audio", None)
            qs = [
                dict(
                    id=str(base + n),
                    number=n,
                    title=f"Synthetic item {n}",
                    question=f"Synthetic item {n}",
                    answer=answers.get(n, "island"),
                )
                for n in range(bounds[i - 1] + 1, bounds[i] + 1)
            ]
            u["groups"] = [dict(type=1, title="One word", questions=qs)]
            if kind == "listening" and i == 2:
                first = dict(
                    type=2,
                    title="Choose TWO letters.",
                    collect_option=dict(
                        list=[dict(title=k, content="Choice " + k) for k in "ABCDE"]
                    ),
                    questions=qs[:2],
                )
                for q in first["questions"]:
                    q["title"] = "Choose two"
                u["groups"] = [first, dict(type=1, title="One word", questions=qs[2:])]
        specimens[f"static/{kind}_tests/" + doc["id"] + ".json"] = doc
    ji = "jijing_10_test_22_part_1_1663"
    part = dict(
        id=ji,
        collection="xiahuar",
        part=1,
        title="Fixture part 1",
        part_name="Part 1",
        test_name="Synthetic Test",
        question_count=1,
        book=10,
        test=22,
        groups=[
            dict(
                type=5,
                items=[
                    dict(
                        id="q1",
                        number=1,
                        question="Synthetic question",
                        title="Synthetic question",
                        answer="tree",
                    )
                ],
            )
        ],
    )
    specimens["static/listening_jijing/parts/" + ji + ".json"] = part
    specimens["static/listening_jijing/catalog.json"] = dict(
        collections=[dict(id="xiahuar", title="Synthetic", part_count=1)],
        books=[
            dict(
                in_book=1,
                book=10,
                title="Synthetic",
                book_name="Synthetic",
                name="Synthetic",
                collection="xiahuar",
                tests=[
                    dict(
                        test_name="Synthetic Test",
                        test=22,
                        name="Synthetic Test",
                        title="Synthetic Test",
                        parts=[part],
                    )
                ],
            )
        ],
    )
    specimens["static/listening_jijing/offline_tests.json"] = dict(tests=[])
    for name, value in specimens.items():
        target = work / name
        target.parent.mkdir(exist_ok=True, parents=True)
        with target.open("x") as f:
            json.dump(value, f)


def select_tests():
    omitted = {
        "test_real_reading_figures_reach_shared_review_at_source_positions_without_regrading",
        "test_real_cambridge_18_q1_keeps_its_list_shaped_evidence",
        "test_cambridge_18_q33_q34_review_stems_identify_their_own_blank",
        "test_real_reading_answer_evidence_is_not_sent_during_simulation",
        "test_all_144_cambridge_simulation_payloads_remove_solution_metadata",
        "test_listening_payload_removes_answers_transcript_and_analysis",
    }
    for module in ["test_ielts_exam_payload", "test_mock_exam_review"]:
        for cls in ast.parse(Path(f"tests/{module}.py").read_text()).body:
            if isinstance(cls, ast.ClassDef):
                for fn in cls.body:
                    if (
                        isinstance(fn, ast.FunctionDef)
                        and fn.name.startswith("test_")
                        and fn.name not in omitted
                    ):
                        print(f"tests.{module}.{cls.name}.{fn.name}")


if __name__ == "__main__":
    select_tests()
