"""Synthetic, read-only reading_test assignments. No grading or delivery service."""

from dataclasses import dataclass, replace

from reader.progress import Conflict, Invalid

DAY = "2026-12-29"
MATERIAL = "ielts11_test1_reading"
SCOPE = 2
TITLE = "The Clock at Lantern Pier"
CHOICES = ["A clock with two hands", "A clock with one hand", "A clock without hands"]
CORRECT = 1


@dataclass(frozen=True)
class Assignment:
    account: str
    number: int
    attempt: int | None = None
    version: int = 1
    available: bool = True

    @property
    def path(self):
        return f"/practice/desktop/reading/{self.number}/{MATERIAL}/{SCOPE}"

    @property
    def mode(self):
        return "review" if self.attempt is not None else "answer"


@dataclass(frozen=True)
class Receipt:
    account: str
    task: int
    choice: int
    round: int
    version: int = 1
    material: str = MATERIAL
    scope: int = SCOPE


class Papers:
    def __init__(self):
        self.tasks = {
            t.number: t
            for t in (
                Assignment("a", 41),
                Assignment("a", 42),
                Assignment("a", 43, 86),
                Assignment("a", 44, 87),
                Assignment("b", 51),
                Assignment("b", 52, 91),
            )
        }
        # Earlier round 85 is deliberately different and cannot be opened.
        self.receipts = {
            85: Receipt("a", 43, 1, 1),
            86: Receipt("a", 43, 2, 2),
            87: Receipt("a", 44, 1, 1),
            88: Receipt("a", 43, 0, 3),
            91: Receipt("b", 52, 0, 1),
        }
        self.generations = dict(a=1, b=1)

    def change(self, number, state):
        """Trusted QA control. Never accept mutations from the page."""
        task = self.tasks[number]
        if state == "withdraw":
            task = replace(task, available=False)
        elif state == "next" and number == 43:
            task = replace(task, attempt=88)
        elif state == "replace" and not task.attempt:
            task = replace(task, version=task.version + 1)
        else:
            raise ValueError("Unknown change")
        self.tasks[number] = task
        self.generations[task.account] += 1

    def receipt(self, task):
        if task.attempt is None:
            return None
        r = self.receipts.get(task.attempt)
        if (
            not r
            or (r.account, r.task, r.version, r.material, r.scope)
            != (task.account, task.number, task.version, MATERIAL, SCOPE)
            or type(r.choice) is not int
            or r.choice not in range(len(CHOICES))
        ):
            raise Conflict
        return r

    def snapshot(self, account, base):
        tasks, records = [], []
        for task in self.tasks.values():
            if task.account != account or not task.available:
                continue
            r = self.receipt(task)
            paper = dict(material=MATERIAL, scope=SCOPE, version=task.version)
            if r:
                correct = int(r.choice == CORRECT)
                paper.update(attempt=task.attempt, round=r.round, correct=correct, total=1)
                records.append(
                    dict(
                        id=task.attempt,
                        task=task.number,
                        kind="reading",
                        title=TITLE,
                        material=MATERIAL,
                        scope=SCOPE,
                        date=DAY,
                        correct=correct,
                        total=1,
                        wrong=1 - correct,
                    )
                )
            tasks.append(
                dict(
                    id=task.number,
                    title=TITLE,
                    date=DAY,
                    category="阅读",
                    source_label="合成样题",
                    status="done" if r else "pending",
                    can_start=not r,
                    desktop_reading=paper,
                )
            )
        return dict(
            **base,
            name="学员甲" if account == "a" else "学员乙",
            api={
                "/api/practice/tasks": dict(groups=dict(today=tasks)),
                "/api/practice/recent": dict(records=records),
                "/api/practice/history?limit=10": dict(records=records),
                "/api/practice/mock-exams": dict(sessions=[]),
                "/api/practice/identity": dict(ok=True, owner_key=base["owner"]),
            },
        )

    def resolve(self, account, base, event):
        if set(event) != {*base, "id", "path", "version", "mode", "attempt"} or (
            type(event["id"]) is not int
            or type(event["version"]) is not int
            or (event["attempt"] is not None and type(event["attempt"]) is not int)
        ):
            raise Invalid
        task = self.tasks.get(event["id"])
        if (
            not task
            or not task.available
            or task.account != account
            or event
            != dict(
                **base,
                id=task.number,
                path=task.path,
                version=task.version,
                mode=task.mode,
                attempt=task.attempt,
            )
        ):
            raise Conflict
        return self.receipt(task)

    def paper(self, account, base, event, story):
        receipt = self.resolve(account, base, event)
        item = dict(
            binding=event,
            title=TITLE,
            passage=story["sentences"][0]["sentence"],
            question="What did Mina find on her first morning?",
            choices=CHOICES,
        )
        if receipt:
            item.update(answer=receipt.choice, correct=CORRECT, round=receipt.round)
        return item
