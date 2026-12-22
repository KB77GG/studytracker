import runpy
from datetime import datetime, timedelta
from types import SimpleNamespace

transition = runpy.run_path("services/exam_integrity_rules.py")["transition"]
policy = dict(mode="enforce", max_leaves=3, max_hidden_seconds=60)
start = datetime(2026, 12, 21, 12)


def fresh():
    return SimpleNamespace(
        exempt=False,
        is_locked=False,
        device_hash=None,
        hidden_at=None,
        last_seen_at=None,
        current_section=None,
        current_page_id=None,
        leave_count=0,
        hidden_seconds=0,
        unlocked_at=None,
        unlock_count=0,
        discard_visible_page_id=None,
        last_visible_client_ts=None,
        hidden_client_ts=None,
        hidden_section=None,
        hidden_page_id=None,
        blur_count=0,
    )


def step(state, kind, ms, section="reading"):
    return transition(
        state,
        policy,
        dict(type=kind, page_id=section, section=section, client_ts=ms),
        now=start + timedelta(milliseconds=ms),
        current_section=section,
        active_sections=[section],
    )


for ms, expected in [(1999, 0), (2000, 1), (59999, 1), (60000, 1)]:
    for section in ("listening", "reading"):
        g = fresh()
        for kind, t in (("hello", 0), ("hidden", 50), ("visible", ms + 50)):
            step(g, kind, t, section)
        assert g.leave_count == expected and g.is_locked == (section == "reading" and ms >= 60000)
        print(section, ms, g.leave_count, g.is_locked)
g = fresh()
step(g, "hello", 0, "listening")
for i in [100, 3200, 6300]:
    step(g, "hidden", i, "listening")
    step(g, "visible", i + 2010, "listening")
assert g.leave_count == 3 and not g.is_locked
for event, t in [("hello", 9000), ("heartbeat", 10000), ("hidden", 10100), ("visible", 12099)]:
    step(g, event, t)
    assert not g.is_locked
step(g, "hidden", 13000)
step(g, "visible", 15000)
assert g.is_locked and g.leave_count == 4
print("SUBJECTS_OK")
