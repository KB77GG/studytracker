"""The school day is the one of Beijing, whatever the time zone of the server is."""

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def server_days(source):
    """Lines which ask the calendar of the server: date.today(), datetime.now().date() ..."""
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        name, owner = node.func.attr, node.func.value
        if name == "today" and isinstance(owner, ast.Name) and owner.id in {"date", "datetime"}:
            yield node.lineno
        elif name == "date" and isinstance(owner, ast.Call) and not owner.args:
            if isinstance(owner.func, ast.Attribute) and owner.func.attr in {"now", "today"}:
                yield node.lineno


class BeijingDayTest(unittest.TestCase):
    def test_nobody_asks_the_calendar_of_the_server(self):
        """Neither the product nor its tests, which run on machines set to UTC."""
        files = [ROOT / "app.py"]
        for folder in ("api", "services", "tests"):
            files += (ROOT / folder).glob("*.py")
        found = [
            f"{path.relative_to(ROOT)}:{line}"
            for path in files
            for line in server_days(path.read_text(encoding="utf-8"))
        ]
        self.assertGreater(len(files), 300)
        self.assertEqual(found, [], "use services.task_date_gate.beijing_today()")

    def test_the_search_finds_them(self):
        for line in ("date.today()", "datetime.now().date()", "datetime.today().date()"):
            self.assertTrue(list(server_days(line)), line)
        for line in ("beijing_today()", "beijing_now().date()", "datetime.now(SHANGHAI).date()"):
            self.assertEqual(list(server_days(line)), [], line)


if __name__ == "__main__":
    unittest.main()
