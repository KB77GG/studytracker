"""The addresses from which the exam pages get the recordings and images of a paper.

One rule for each field, for the page, the review and the checks before an exam: a check with a
rule of its own could pass a picture which the student then does not see. The rules for listening
and reading follow their pages, and test_mock_exam_media.py holds the two against each other.
"""

import re

ASSET = re.compile(r"/practice/sprint/assets/[a-f0-9]{64}\.(?:png|jpg|jpeg|webp|gif)")
OWN_IMAGE = re.compile(r"/static(?:/{1,2}[\w-][\w.-]*)+\.(?:png|jpe?g|webp|gif|svg)", re.A | re.I)
NOWHERE = re.compile(r"aliyuncs\.com/?\Z")  # ends the address which the source has for "no image"


def _text(value):
    return value if isinstance(value, str) else ""


def recording(part):
    """Of a listening part, like ``sectionAudioUrl``."""
    path = _text(part.get("audio"))
    here = path.startswith("/") and not path.startswith("//")
    return path if here else "/static/listening/" + path


def image(section, group):
    """Of a group of questions, "" when the page shows none. Like ``imageSrc`` and ``renderGroup``."""
    if path := _text(group.get("img_local")):
        return "/static/" + path
    address = _text(group.get("img_url"))
    if section == "reading" or ASSET.fullmatch(address):
        return address
    elsewhere = re.match(r"https?://", address) and not NOWHERE.search(address)
    return address if elsewhere else ""


def figure(entry):
    """In the text of a reading passage, like ``renderFigure``."""
    url = _text(entry.get("url"))
    return url if ASSET.fullmatch(url) else "/static/" + url


def picture(task):
    """Of a writing task, "" without one. Its files are below static/writing_tests, or anywhere
    under /static/ when the paper says so."""
    path = _text(task.get("image")).strip().replace("\\", "/")
    if not path or ".." in path.split("/"):
        return ""
    if path.startswith("/static/"):
        return path
    path = path.lstrip("/")
    return "/static/" + ("" if path.startswith("writing_tests/") else "writing_tests/") + path


def recordings(paper):
    """[(what it is, its address)] of a listening paper."""
    parts = enumerate(paper.get("sections") or [], 1)
    return [(f"第 {number} 部分的录音", recording(part)) for number, part in parts]


def files(section, paper):
    return (recordings(paper) if section == "listening" else []) + images(section, paper)


def images(section, paper):
    """[(what it is, its address)] of everything which the page of this paper shows."""
    if section == "writing":
        tasks = [task for task in paper["tasks"] if task.get("image")]
        return [(f" Task {task['task']} 的题图", picture(task)) for task in tasks]
    found = []
    for number, unit in enumerate(paper["sections" if section == "listening" else "passages"], 1):
        if section == "reading":
            figures = (unit.get("content") or {}).get("images") or []
            found += [(f"第 {number} 篇的插图", figure(entry)) for entry in figures]
        for group in unit["groups"]:
            if address := image(section, group):
                found.append((f"第 {group['questions'][0]['number']} 题的题图", address))
    return found
