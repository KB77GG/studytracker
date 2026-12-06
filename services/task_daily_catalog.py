"""Answer-free weekly ranking choices for manual assignment pickers."""

from services.exam_sprint_catalog import load_sprint_catalog

KINDS = frozenset({"exam_sprint_reading", "exam_sprint_listening"})


def catalog_items(root, kind):
    subject = kind.removeprefix("exam_sprint_")
    catalog = load_sprint_catalog(root, subject)
    items = []
    for group in catalog["groups"]:
        for item in group["items"]:
            if subject == "reading":
                form = {
                    "source": "reading",
                    "reading_test_id": item["selection_id"],
                    "reading_passage_number": item["passage"],
                }
            else:
                form = {
                    "source": "listening",
                    "listening_resource_type": "jijing",
                    "listening_exercise_id": "sprint:" + item["selection_id"],
                }
            items.append(
                {
                    "id": item["selection_id"],
                    "label": item["label"],
                    "question_count": item["question_count"],
                    "planned_minutes": 20 if subject == "reading" else 10,
                    "part": item["part"],
                    "rank": item["rank"],
                    "selection": {"form": form},
                }
            )
    return items, {
        "updated_at_label": catalog["updated_at_label"],
        "stale": catalog["stale"],
    }
