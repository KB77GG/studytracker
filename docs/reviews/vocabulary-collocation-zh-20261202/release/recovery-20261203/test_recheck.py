"""Cloud response isolation and independent approval contract (no network/DB)."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location(
    "recovery_recheck", Path(__file__).with_name("recheck.py")
)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class Response:
    status_code = 200

    def __init__(self, items):
        self.items = items

    def json(self):
        return {"choices": [{"message": {"content": json.dumps({"items": self.items})}}]}


class RecheckContract(unittest.TestCase):
    def job(self):
        return {
            "batch": "test",
            "sources": [
                {
                    "id": i,
                    "word": "English",
                    "translation": "英语",
                    "usage_pattern": "speak English; English literature/culture",
                    "prior_review": {
                        "status": "source_issue",
                        "reason": "OLD_UNTRUSTED_REASON",
                        "usage_pattern_glosses": [],
                    },
                }
                for i in (1, 2)
            ],
        }

    def row(self, i, status="approved", zh=None):
        return {
            "id": i,
            "status": status,
            "reason": "核对结果",
            "zh": ["说英语", "英国文学/文化"] if zh is None else zh,
        }

    def test_bad_word_isolated_and_english_fixed(self):
        responses = [
            Response([self.row(1), self.row(2, zh=["缺少一条"])]),
            Response([self.row(1)]),
        ]
        with (
            patch("api.qwen._api_key", return_value="test-placeholder"),
            patch("requests.post", side_effect=responses) as post,
        ):
            result = worker.work(self.job())
        self.assertEqual([r["status"] for r in result["final"]], ["approved", "uncertain"])
        self.assertEqual(result["final"][0]["pairs"][1]["en"], "English literature/culture")
        for call in post.call_args_list:
            self.assertNotIn("OLD_UNTRUSTED_REASON", json.dumps(call.kwargs["json"]))
        second_input = json.loads(post.call_args_list[1].kwargs["json"]["messages"][1]["content"])
        self.assertEqual([r["id"] for r in second_input], [1])

    def test_second_review_can_reject(self):
        responses = [
            Response([self.row(1), self.row(2, "source_issue")]),
            Response([self.row(1, "uncertain")]),
        ]
        with (
            patch("api.qwen._api_key", return_value="test-placeholder"),
            patch("requests.post", side_effect=responses),
        ):
            result = worker.work(self.job())
        self.assertFalse(any(r["status"] == "approved" for r in result["final"]))

    def test_failed_second_review_cannot_publish_first(self):
        with (
            patch("api.qwen._api_key", return_value="test-placeholder"),
            patch(
                "requests.post",
                side_effect=[Response([self.row(1), self.row(2)]), RuntimeError("provider_error")],
            ),
        ):
            result = worker.work(self.job())
        self.assertNotIn("final", result)
        self.assertEqual(result["error"], "provider_error")


if __name__ == "__main__":
    unittest.main()
