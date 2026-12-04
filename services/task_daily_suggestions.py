"""Next-in-line suggestions; never write or guess a task.

`suggest` is the daily desk's opt-in suggestion after verified completion;
`line_of` / `next_form` are shared with the follow-up board's assign plan.
"""

from services import task_batch_matching as matching
from services import task_batch_progress as progress
from services import task_daily_desk as desk
from services import task_daily_resources as adapters
from services import task_planner as planner


def suggest(data, actor_id, now=None):
    planner._actor(actor_id)
    profile = planner._student(data.get("student_id"))
    source = desk._source(data.get("source_task_id"), profile)
    target = planner._date(data.get("date"), now).isoformat()
    if desk.workflow(source, profile)[0] != "completed":
        raise ValueError("这项尚未完成，先处理原任务后再继续新内容")
    seqs, vocab, index = progress.Sequences(), progress._Vocabulary(), matching.CatalogIndex()
    state = progress._StudentState(profile, [], seqs, vocab, index)
    _key, original, normalized, relevant = line_of(source, state, seqs, vocab)
    if not relevant or relevant[0].id != source.id:
        raise ValueError("该系列已有更新的布置记录，请先核对今天和未来的安排")
    from services.task_daily_history import parent_graph

    graph = parent_graph(profile.full_name, state.tasks)
    ancestors = set()
    for task in relevant:
        ancestors.update(desk._ancestry(task, graph) - {task.id})
    if any(
        desk.workflow(t, profile)[0] not in {"completed", "submitted"}
        for t in relevant
        if t.id not in ancestors
    ):
        raise ValueError("同一系列还有未完成任务，请先核对补做或原位选题")
    form, title = next_form(state, normalized, original, index)
    return {
        "student_id": profile.id,
        "student_name": profile.full_name,
        "date": target,
        "minutes": source.planned_minutes or 20,
        "title": title,
        "form": form,
        "basis": f"依据已完成任务：{source.date} · {source.detail}",
    }


def line_of(source, state, seqs, vocab):
    """The learning line a task belongs to.

    Returns (line key, the task's own form, progress item, line tasks newest first).
    Raises ValueError for tasks without a reliable textbook order.
    """
    original = adapters.form_from_task(source)
    normalized = progress._item(_item(source, original))
    if normalized["kind"] == "dictation":
        book = vocab.by_id.get(source.dictation_book_id)
        if not book:
            raise ValueError("原词书已停用，请原位选择下一段")
        family = vocab.family(book)
        relevant = [
            t
            for t in state.tasks
            if t.dictation_book_id in vocab.by_id
            and vocab.family(vocab.by_id[t.dictation_book_id]) == family
        ]
        return ("dictation", family), original, normalized, relevant
    entries = seqs.entries(normalized["kind"], normalized["unit"])
    hits = [
        i
        for locator in progress._task_locators(source)
        for i in seqs.hits(normalized["kind"], normalized["unit"], locator)
    ]
    if not hits:
        raise ValueError("这份内容没有可靠的教材顺序，请原位选题")
    series = entries[hits[0]]["series"]
    normalized["start_id"] = entries[hits[0]]["id"]
    relevant = [
        t
        for t in state.tasks
        if any(
            seqs.hits(normalized["kind"], normalized["unit"], loc, series)
            for loc in progress._task_locators(t)
        )
    ]
    return (normalized["kind"], normalized["unit"], series), original, normalized, relevant


def next_form(state, normalized, original, index, cursor=0):
    """The next unassigned item after the line's latest task, as a desk form + title."""
    pick, problem = state.next(cursor, normalized)
    if problem:
        raise ValueError(problem)
    selected = index.by_id(normalized["kind"], None, pick["content_id"])
    if not selected:
        raise ValueError("下一份资源不可用，请原位选题")
    form = _form(normalized["kind"], selected["selection"], pick, original)
    return form, adapters.prepare_form(form)["title"]


def _item(task, form):
    common = {"count": 1, "minutes": task.planned_minutes or 20}
    if task.dictation_book_id:
        if not task.dictation_word_end:
            raise ValueError("原任务没有明确结束词序，请原位选择下一段")
        return dict(
            common,
            kind="dictation",
            unit="words",
            start_id=str(task.dictation_book_id),
            count=task.dictation_word_end - (task.dictation_word_start or 1) + 1,
        )
    if task.reading_test_id and task.reading_passage_number:
        return dict(common, kind="reading_passage", unit="all")
    if task.listening_exercise_id and task.listening_resource_type == "cambridge_test":
        return dict(
            common,
            kind="listening_test",
            unit="section" if form["listening_section_number"] else "test",
        )
    if task.listening_exercise_id and task.listening_resource_type in {None, "", "intensive"}:
        if form.get("question_ids"):
            raise ValueError("原任务只练选定句子，请原位确认下一段范围")
        return dict(common, kind="intensive", unit="section")
    raise ValueError("这类任务需要老师选内容，请使用原位选题")


def _form(kind, selection, pick, original):
    if kind == "dictation":
        return dict(
            original,
            material_id=f"dictation-{selection['book_id']}",
            dictation_word_start=pick["word_start"],
            dictation_word_end=pick["word_end"],
        )
    if kind == "reading_passage":
        return dict(
            original,
            reading_test_id=selection["test_id"],
            reading_passage_number=selection["passage_number"],
        )
    if kind == "listening_test":
        return dict(
            original,
            listening_exercise_id=selection["test_id"],
            listening_section_number=selection["section_number"],
        )
    return dict(original, listening_exercise_id=selection["exercise_id"])
