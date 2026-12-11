"""Check a pilot delivery against the frozen templates and the project v1 checker."""

import hashlib
import json
import re
import sys
from pathlib import Path

from validate_reading_study import load_source_passages, validate_sample

ROOT = Path(__file__).resolve().parent
FROZEN_FIELDS = ("id", "paragraph_label", "sentence_index", "sentence")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_artifact(path, sha256):
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise ValueError(f"{path.name}: frozen input changed")


def check_passage(folder, item):
    filename = item["passage_id"] + ".json"
    template_path = ROOT / "templates" / filename
    source_path = ROOT / item["source_file"]
    check_artifact(template_path, item["template_sha256"])
    check_artifact(source_path, item["source_file_sha256"])
    template = read_json(template_path)
    submitted_path = folder / filename
    submitted = read_json(submitted_path)
    if not isinstance(submitted, dict):
        return [f"{filename}: expected a JSON object"]
    expected_header = {k: v for k, v in template.items() if k != "sentences"}
    submitted_header = {k: v for k, v in submitted.items() if k != "sentences"}
    if submitted_header != expected_header or type(submitted.get("schema_version")) is not int:
        return [f"{filename}: preserve all template metadata"]
    rows = submitted.get("sentences")
    if not isinstance(rows, list) or len(rows) != item["analysis_sentence_count"]:
        return [f"{filename}: expected {item['analysis_sentence_count']} sentences"]
    errors = validate_sample(submitted_path, load_source_passages(source_path))
    for expected, row in zip(template["sentences"], rows, strict=True):
        prefix = f"{filename} {expected['id']}"
        if not isinstance(row, dict):
            continue
        if type(row.get("sentence_index")) is not int or any(
            row.get(key) != expected[key] for key in FROZEN_FIELDS
        ):
            errors.append(f"{prefix}: frozen sentence, label, ID or index changed")
        if not isinstance(row.get("translation"), str):
            errors.append(f"{prefix}: translation must be text")
        for part in row.get("structure") or []:
            if not isinstance(part, dict):
                continue
            if type(part.get("level")) is not int or part["level"] < 1:
                errors.append(f"{prefix}: structure level must start at 1")
            fragment = part.get("text")
            if not isinstance(fragment, str) or not fragment.strip():
                errors.append(f"{prefix}: structure fragment must be nonempty text")
                continue
            source = expected["sentence"]
            pattern = re.escape(fragment)
            if fragment[0].isalnum():
                pattern = r"(?<![^\W_])" + pattern
            if fragment[-1].isalnum():
                pattern += r"(?![^\W_])"
            if not re.search(pattern, source):
                errors.append(f"{prefix}: structure fragment is not verbatim at word boundaries")
        for point in row.get("difficult_points") or []:
            if not isinstance(point, str):
                errors.append(f"{prefix}: difficult_points items must be text")
        for expression in row.get("expressions") or []:
            if isinstance(expression, dict) and any(
                not isinstance(expression.get(k), str) for k in ("text", "meaning_zh")
            ):
                errors.append(f"{prefix}: expression fields must be text")
    return errors


def main():
    folder = Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "submission"
    manifest = read_json(ROOT / "materials" / "manifest.json")
    items = manifest["passages"]
    expected_names = {item["passage_id"] + ".json" for item in items}
    actual_names = {path.name for path in folder.glob("*.json")}
    if expected_names != actual_names:
        print(f"ERROR missing={sorted(expected_names - actual_names)} extra={sorted(actual_names - expected_names)}")
        return 1
    failures = []
    for item in items:
        try:
            errors = check_passage(folder, item)
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
            errors = [f"{item['passage_id']}: {error}"]
        if errors:
            failures.extend(errors)
        else:
            print(f"OK {item['passage_id']}: {item['analysis_sentence_count']} sentences")
    if failures:
        print("\n".join(f"ERROR {line}" for line in failures))
        return 1
    print(f"PASS {len(items)} passages / {sum(item['analysis_sentence_count'] for item in items)} sentences")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
