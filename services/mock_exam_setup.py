"""Which papers a mock exam consists of, whether a teacher picks them or copies another exam."""

import re
import secrets
from dataclasses import dataclass, field

from models import MockExam, db
from services import exam_sprint_papers as sprint
from services import mock_exam_media as media
from services import mock_exam_paper_copy as papers
from services.exam_sprint_papers import SprintPaperError
from services.mock_exam_paper_copy import SECTIONS

DEFAULT_MINUTES = {"listening": 32, "reading": 60, "writing": 60}


@dataclass
class Setup:
    """``composed`` papers exist in memory only until ``store``.

    ``unknown`` names recordings and images which somebody has to try in a browser.
    """

    ids: dict
    minutes: dict
    composed: dict = field(default_factory=dict)
    unknown: list = field(default_factory=list)

    def sections(self):
        return [k for k in SECTIONS if self.ids.get(k) or k in self.composed]

    def store(self, root):
        """Write the composed papers; the files which did not exist before are returned."""
        created = []
        for section, paper in self.composed.items():
            path = sprint.paper_path(root, paper)
            if not path.exists():
                created.append(path)
            self.ids[section] = sprint.save_sprint_paper(root, paper)
        return created

    def exam(self, name, pincode, created_by):
        return MockExam(
            name=name,
            pincode=pincode,
            created_by=created_by,
            is_active=True,
            **{f"{k}_test_id": self.ids.get(k) or None for k in SECTIONS},
            **{f"{k}_minutes": self.minutes[k] for k in SECTIONS},
        )


def pincode():
    """Five letters or digits which are easy to read out."""
    return (re.sub(r"[^A-Z0-9]", "", secrets.token_urlsafe(6).upper()) + "PIN")[:5]


def unused_pincode():
    while MockExam.query.filter_by(pincode=(code := pincode())).first():
        pass
    return code


def of_exam(exam):
    return Setup(
        ids={k: getattr(exam, f"{k}_test_id") for k in SECTIONS if getattr(exam, f"{k}_test_id")},
        minutes={k: getattr(exam, f"{k}_minutes") for k in SECTIONS},
    )


def _minutes(value, default):
    try:
        return min(180, max(1, int(value or default)))
    except (TypeError, ValueError):
        return default


def _whole(section, paper, test_id):
    """Tell the teacher now what would stop the students at the start of the exam."""
    if reason := papers.obstacle(section, papers.freeze(section, paper), test_id):
        raise SprintPaperError(f"所选试卷不能使用：{reason}。请换一套，或先改正题库。")
    return media.unknown(section, paper)


def from_form(form, root, catalogs, library, kept=None):
    """Validate every section before anything is saved.

    ``kept`` is the setup of the sitting under way: a source of "keep" takes its paper along.
    """
    kept = kept or Setup({}, DEFAULT_MINUTES)
    setup = Setup({}, {k: _minutes(form.get(f"{k}_minutes"), kept.minutes[k]) for k in SECTIONS})
    for section in ("listening", "reading"):
        source = form.get(f"{section}_source", "existing")
        if source == "sprint":
            setup.composed[section] = sprint.compose_sprint_paper(
                root, section, form.getlist(f"{section}_sprint_part"), catalog=catalogs[section]
            )
            setup.unknown += _whole(section, setup.composed[section], f"sprint_{section}")
        elif source == "existing" or (source == "keep" and kept.ids.get(section)):
            chosen = kept.ids[section] if source == "keep" else form.get(f"{section}_test_id", "")
            chosen = chosen.strip()
            if not chosen or not (paper := library(section, chosen)):
                raise SprintPaperError("请选择有效的听力和阅读题目。")
            setup.unknown += _whole(section, paper, chosen)
            setup.ids[section] = chosen
        else:
            raise SprintPaperError("请选择有效的题库来源。")
    writing = form.get("writing_test_id", "").strip()
    if writing:
        if not (paper := library("writing", writing)):
            raise SprintPaperError("所选写作题目不存在。")
        setup.unknown += _whole("writing", paper, writing)
        setup.ids["writing"] = writing
    return setup


def discard(paths):
    """Remove papers which this attempt wrote, unless an exam refers to them meanwhile.

    Call it under the writer slot: whoever refers to such a paper stores it under the same slot.
    """
    for path in paths:
        used = db.session.query(MockExam.id).filter(
            db.or_(MockExam.listening_test_id == path.stem, MockExam.reading_test_id == path.stem)
        )
        if not used.first():
            path.unlink(missing_ok=True)
