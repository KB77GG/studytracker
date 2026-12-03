"""Check bulk response handling without provider calls or a database."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))
spec = importlib.util.spec_from_file_location("translation_worker", HERE / "translate_remote.py")
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class TranslationContractTest(unittest.TestCase):
    def call(self, function, result, *args):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": json.dumps({"items": result})}}]
        }
        with (
            patch.object(worker, "_api_key", return_value="synthetic-key"),
            patch.object(worker.requests, "post", return_value=response),
        ):
            return function(*args)

    def test_one_uncertain_word_preserves_other_candidate(self):
        source = [
            {"id": 1, "word": "reserve", "usage_pattern": "nature reserve; in reserve"},
            {"id": 2, "word": "x", "usage_pattern": "x"},
        ]
        result = self.call(
            worker.generate_candidates,
            [{"id": 1, "zh": ["自然保护区", "留作备用"]}, {"id": 2, "zh": []}],
            source,
        )
        self.assertEqual(
            result,
            [
                {
                    "id": 1,
                    "usage_pattern_glosses": [
                        {"en": "nature reserve", "zh": "自然保护区"},
                        {"en": "in reserve", "zh": "留作备用"},
                    ],
                }
            ],
        )

    def test_incomplete_review_cannot_approve(self):
        source = [{"id": 1, "word": "reserve", "usage_pattern": "nature reserve; in reserve"}]
        draft = [
            {
                "id": 1,
                "usage_pattern_glosses": [
                    {"en": "nature reserve", "zh": "自然保护区"},
                    {"en": "in reserve", "zh": "留作备用"},
                ],
            }
        ]
        result = self.call(
            worker.semantic_review,
            [{"id": 1, "status": "approved", "reason": "", "zh": ["合并错误"]}],
            source,
            draft,
        )
        self.assertEqual(result[0]["status"], "uncertain")
        self.assertEqual(result[0]["usage_pattern_glosses"], draft[0]["usage_pattern_glosses"])

    def test_review_preserves_source_english(self):
        source = [{"id": 1, "word": "reserve", "usage_pattern": "reserve a table/seat"}]
        draft = [{"id": 1, "usage_pattern_glosses": [{"en": "reserve a table/seat", "zh": "预订"}]}]
        result = self.call(
            worker.semantic_review,
            [{"id": 1, "status": "approved", "reason": "补全宾语", "zh": ["预订餐桌／座位"]}],
            source,
            draft,
        )
        self.assertEqual(
            result[0]["usage_pattern_glosses"],
            [{"en": "reserve a table/seat", "zh": "预订餐桌／座位"}],
        )


if __name__ == "__main__":
    unittest.main()
