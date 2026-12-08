"""Read-only verification of exported review artifacts against original sources."""

import csv
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile

REPORT = Path(__file__).resolve().parent
ROOT = REPORT.parents[3]
OUTPUT = ROOT / "outputs/01a2372f-57bb-7a72-9972-346d75d0f874"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def main():
    original = json.loads((ROOT / "tmp/claude-review-353-20261203/build-data.json").read_text())["rows"]
    xlsx = OUTPUT / "搭配中文_353条_Claude审阅.xlsx"
    csv_path = OUTPUT / "搭配中文_353条_Claude审阅.csv"
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        exported_csv = list(csv.DictReader(stream))
    assert len(exported_csv) == 353
    review_keys = ["审阅结论", "建议英文（完整）", "建议中文（逐条）", "审阅理由与参考来源", "置信度"]
    for src, row in zip(original, exported_csv, strict=True):
        for key, value in src.items():
            actual = row[key]
            if isinstance(value, list):
                assert json.loads(actual) == value, (src["word_id"], key)
            else:
                assert actual == ("" if value is None else str(value)), (src["word_id"], key)
        assert all(not row[key] for key in review_keys)
    with ZipFile(xlsx) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ["".join(si.itertext()) for si in ET.fromstring(archive.read("xl/sharedStrings.xml"))]

        def read_cells(xml):
            data = {}
            for cell in xml.findall(".//s:sheetData/s:row/s:c", NS):
                assert cell.find("s:f", NS) is None, "Unexpected formula"
                if cell.get("t") == "s":
                    value = strings[int(cell.find("s:v", NS).text)]
                elif cell.get("t") == "inlineStr":
                    value = "".join(cell.find("s:is", NS).itertext())
                else:
                    value = cell.findtext("s:v", default="", namespaces=NS)
                data[cell.get("r")] = value
            return data

        sheets = [ET.fromstring(archive.read(f"xl/worksheets/sheet{n}.xml")) for n in (1, 2)]
        review, context = [read_cells(sheet) for sheet in sheets]
        panes = [sheet.find("s:sheetViews/s:sheetView/s:pane", NS).attrib for sheet in sheets]
        for pane in panes:
            assert pane.get("state") == "frozen" and pane.get("xSplit") == "2" and pane.get("ySplit") == "5", pane
        for n, src in enumerate(original, start=6):
            expected = [str(src["word_id"]), src["word_display"], src["meaning_current"], src["usage_pattern_original"], src["prior_concern_unverified"]]
            assert [review.get(f"{col}{n}", "") for col in "ABCDE"] == expected, n
            assert all(not review.get(f"{col}{n}", "") for col in "FGHIJ"), n
            expected_context = [str(src["word_id"]), str(src["book_id"]), src["word_raw"], src["accepted_answers_raw"] or "", src["translation_raw"] or "", src["core_meaning_zh_raw"] or "", src["usage_pattern_original"], src["prior_status"], src["concern_origin"], "\n\n".join(p["en"] + "\n" + p["zh"] for p in src["previous_candidate_unadopted"]), src["source_sha256"]]
            assert [context.get(f"{col}{n}", "") for col in "ABCDEFGHIJK"] == expected_context, n
        assert len({review[f"A{n}"] for n in range(6, 359)}) == 353
        validations = sheets[0].findall("s:dataValidations/s:dataValidation", NS)
        assert {v.get("sqref") for v in validations} == {"F6:F358", "J6:J358"}
        assert all(v.get("type") == "list" for v in validations)
        assert "仍无法判断" in validations[0].findtext("s:formula1", namespaces=NS)
        tables = [ET.fromstring(archive.read(f"xl/tables/table{n}.xml")) for n in (1, 2)]
        assert [table.find("s:autoFilter", NS).get("ref") for table in tables] == ["A5:J358", "A5:K358"]
    artifacts = [xlsx, csv_path, OUTPUT / "给Claude的审阅说明.md"]
    result = {
        "rows_checked": 353, "unique_word_ids": 353,
        "csv_all_context_values_match": True, "xlsx_both_sheets_values_match": True,
        "review_fields_all_blank": True, "no_formulas": True,
        "frozen_rows": 5, "frozen_columns": 2,
        "filterable_tables": 2, "dropdown_ranges": ["F6:F358", "J6:J358"],
        "artifacts": [{"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in artifacts],
        "native_excel_open_test": "not performed; exported OOXML verified",
    }
    (REPORT / "output-validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
