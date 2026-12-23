"""Only for a disposable c03a0c42 export and its network-denied unittest runner."""
import json
import subprocess
from pathlib import Path
from tests.test_mock_exam_paper_copy import WebPaperTest


class LastSecondsProbe(WebPaperTest):
    def exercise(self, timed_out):
        script = Path(__file__).with_name("last-seconds.cjs")
        steps = json.loads(subprocess.check_output(["node", str(script)], text=True))
        paper = self.s.paper("reading")
        payload = json.loads(paper.read_text())
        payload["passages"][0]["groups"].append({
            "group_id": "g2", "type": 3, "desc": "Write two words.",
            "questions": [{"id": "2", "number": 2, "title": "This means ______.", "answer": "learning matters"}],
        })
        paper.write_text(json.dumps(payload))
        self.begin("reading")
        put, submit = steps[-1]["requests"]
        self.assertEqual(self.draft("reading", put["answers"]), 200)
        if timed_out:
            self.s.expire("reading", 0)
        response = self.post("submit-reading", answers=submit["answers"])
        grade = self.score("reading")
        print("timed_out", timed_out, "auto", response["auto_submitted"], "score", grade)
        self.assertEqual(grade, (0, 2) if timed_out else (2, 2))

    def test_timer(self):
        self.exercise(True)

    def test_control(self):
        self.exercise(False)
