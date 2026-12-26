"""Only in timing.sh's disposable Git export. Reproduce fixture shapes, never copy a real library."""

import ast
import json
import os
import sys
from pathlib import Path

tree = Path.cwd().resolve()
assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
if (
    not tree.name.startswith("sage-review6.")
    or tree != Path(os.environ["TMPDIR"]).resolve()
    or (tree / ".git").exists()
):
    raise RuntimeError("Use the private export")
paper = ast.parse((tree / "tests/exam_integrity_e2e_support.py").read_text())
paper.body = [n for n in paper.body if getattr(n, "name", None) == "exam_payload"]
ctx = {}
exec(compile(paper, "exam_payload", "exec"), ctx)


def put(folder, name, data):
    d = tree / "static" / folder
    d.mkdir(exist_ok=True, parents=True)
    (d / (name + ".json")).write_text(json.dumps(dict(data, id=name)))


for kind in ("reading", "listening", "writing"):
    for i in range(100):
        suffix = "_reading" if kind == "reading" else ""
        put(kind + "_tests", f"ielts{i + 450}_test1{suffix}", ctx["exam_payload"](kind))
reading = ctx["exam_payload"]("reading")
template = reading["passages"][0]
group = template["groups"][0]
reading["passages"] = [
    dict(
        template,
        id=f"p{i}",
        passage=i,
        groups=[
            dict(
                group,
                group_id=f"g{i}",
                questions=[
                    dict(group["questions"][0], id=str(q), number=q, answer="NOT GIVEN")
                    for q in numbers
                ],
            )
        ],
    )
    for i, numbers in enumerate((range(1, 14), range(14, 27), range(27, 41)), 1)
]
put("reading_jijing", "reading_jijing_92_test_58", reading)
for part in [1, 2]:
    name = f"jijing_10_test_22_part_{part}_{1662 + part}"
    put(
        "listening_jijing/parts",
        name,
        dict(
            title="Synthetic",
            part=part,
            part_id=name,
            groups=reading["passages"][0]["groups"],
            audio=dict(local_path="audio/synthetic.mp3"),
        ),
    )
folder = tree / "data/writing_library"
folder.mkdir(parents=True, exist_ok=True)
example = (
    "Synthetic examples describe an imaginary lesson with enough words to test a local typing task. "
    * 3
)
detail = {
    key: example
    for key in "claim example_en title_zh claim_en nuance why result_en example result".split()
}
writing = dict(
    title_en=example,
    title_zh=example,
    topic_zh=example,
    overview=example,
    position_zh=example,
    intro=example,
    conclusion=example,
    details=[detail, detail],
    arguments=[detail, detail],
)
topics = [
    dict(
        id=f"topic{i}",
        title_en=example,
        title_zh=example,
        code=str(i),
        thesis_en=example,
        conclusion_en=example,
        logic_chains=[detail] * 4,
        expressions=[example] * 8,
        prompts=[dict(sequence=j) for j in range(i, 252, 27)],
    )
    for i in range(27)
]
catalog = [
    dict(
        writing,
        id=f"t{1 if i <= 10 else 2}-{i:03d}",
        task="task1" if i <= 10 else "task2",
        sequence=i,
    )
    for i in range(1, 41)
]
(folder / "pilot_40.json").write_text(json.dumps(dict(exercises=catalog)))
(folder / "mother_topics.json").write_text(json.dumps(dict(topics=topics)))
