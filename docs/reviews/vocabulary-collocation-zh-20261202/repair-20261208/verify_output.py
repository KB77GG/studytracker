"""Verify saved XLSX/CSV/JSON agree, and immutable source cells stayed intact."""

import csv
import hashlib
import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

REPORT = Path(__file__).resolve().parent
ROOT = REPORT.parents[3]
OUTPUT = ROOT / "outputs/01a2372f-57bb-7a72-9972-346d75d0f874/repair-20261208"
spec = importlib.util.spec_from_file_location("audit_reader", REPORT.parent / "claude-result-20261204/audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def main():
    pack = json.loads((REPORT / "final-review.json").read_text())
    data = pack["rows"]
    files = [OUTPUT / f"搭配中文_353条_回修完成.{ext}" for ext in ("xlsx", "csv", "json")]
    old, _ = audit.load(REPORT.parent / "claude-result-20261204/source/collocation_review_353.xlsx")
    new, active = audit.load(files[0])
    assert set(new) == set(old) == {"待审清单", "来源上下文", "审阅说明"}
    assert not active and not any(s["formulas"] for s in new.values())
    # Ignore representational differences in absent versus empty cells.
    old_context, new_context = old["来源上下文"]["cells"], new["来源上下文"]["cells"]
    for cell in old_context.keys() | new_context.keys():
        assert old_context.get(cell, "") == new_context.get(cell, ""), cell
    main_cells = new["待审清单"]["cells"]
    for cell in old["待审清单"]["cells"]:
        if cell[0] in "ABCDE":
            assert main_cells.get(cell, "") == old["待审清单"]["cells"][cell], cell
    refs = list(dict.fromkeys(url for row in data for url in row["references"]))
    for row in data:
        n = row["excel_row"]
        rationale = row["rationale"]
        if row["references"]:
            rationale += "\n依据：" + " ".join(f"[{refs.index(u) + 1}]" for u in row["references"]) + "（见审阅说明）"
        expected = [row["decision"], row["usage_pattern_after"] or "", "\n".join(g["zh"] for g in row["glosses"]), rationale, row["confidence"]]
        assert [main_cells.get(f"{c}{n}", "") for c in "FGHIJ"] == expected, row["word_id"]
        assert main_cells[f"A{n}"] == str(row["word_id"])
    for name in ("待审清单", "来源上下文"):
        pane = new[name]["panes"][0]
        assert pane.get("xSplit") == "2" and pane.get("ySplit") == "5" and pane.get("state") == "frozen"
    old_dv = [(v["sqref"], v["type"], v["formula1"]) for v in old["待审清单"]["validations"]]
    new_dv = [(v["sqref"], v["type"], v["formula1"]) for v in new["待审清单"]["validations"]]
    assert new_dv == old_dv
    with ZipFile(files[0]) as z:
        table_files = [p for p in z.namelist() if p.startswith("xl/tables/") and p.endswith(".xml")]
        table_ranges = {ET.fromstring(z.read(p)).find("s:autoFilter", audit.NS).get("ref") for p in table_files}
        assert table_ranges == {"A5:J358", "A5:K358"}
    with files[1].open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    assert len(csv_rows) == 353
    for src, csv_row in zip(data, csv_rows, strict=True):
        for key, value in csv_row.items():
            if key in ("glosses", "references"):
                assert json.loads(value) == src[key]
            else:
                assert value == ("" if src[key] is None else str(src[key])), (src["word_id"], key)
    assert json.loads(files[2].read_text()) == pack
    assert len({r["word_id"] for r in data}) == 353
    guide = new["审阅说明"]["cells"]
    for index, decision in enumerate(("原文可用，仅补中文", "需修正英文及中文", "建议移除补充", "仍无法判断"), 4):
        assert int(guide[f"B{index}"]) == pack["summary"]["decisions"].get(decision, 0)
    assert int(guide["B8"]) == 353
    result = {
        "rows": 353, "xlsx_csv_json_exact_match": True,
        "original_source_columns_and_context_unchanged": True,
        "sheets": list(new), "filter_tables": 2, "dropdown_lists_preserved": 2,
        "frozen_rows": 5, "frozen_columns": 2, "summary_matches_detail": True,
        "artifacts": [{"path": str(f.relative_to(ROOT)), "bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in files],
        "native_excel_open_test": "not performed; OOXML and artifact-render verification only",
    }
    (REPORT / "output-validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
