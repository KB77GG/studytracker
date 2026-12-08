"""Inspect returned XLSX as inert OOXML and compare with the issued workbook."""

import hashlib
import json
import posixpath
import re
import shutil
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

REPORT = Path(__file__).resolve().parent
ROOT = REPORT.parents[3]
INPUT = Path("/tmp/codex-remote-attachments/01a2372f-57bb-7a72-9972-346d75d0f874/BB541548-1A69-4771-AE35-B880B6403995/1-collocation_review_353.xlsx")
ORIGINAL = ROOT / "outputs/01a2372f-57bb-7a72-9972-346d75d0f874/搭配中文_353条_Claude审阅.xlsx"
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
DECISIONS = ["原文可用，仅补中文", "需修正英文及中文", "建议移除补充", "仍无法判断"]


def load(path):
    result = {}
    with ZipFile(path) as archive:
        strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ["".join(t.text or "" for t in si.findall(".//s:t", NS)) for si in ET.fromstring(archive.read("xl/sharedStrings.xml"))]
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
        for sheet in ET.fromstring(archive.read("xl/workbook.xml")).find("s:sheets", NS):
            target = rels[sheet.get(f"{{{REL}}}id")]
            filename = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            xml = ET.fromstring(archive.read(filename))
            cells, formulas = {}, []
            for cell in xml.findall(".//s:sheetData/s:row/s:c", NS):
                if cell.find("s:f", NS) is not None:
                    formulas.append(cell.get("r"))
                if cell.get("t") == "s":
                    value = strings[int(cell.findtext("s:v", namespaces=NS))]
                elif cell.get("t") == "inlineStr":
                    value = "".join(t.text or "" for t in cell.findall(".//s:t", NS))
                else:
                    value = cell.findtext("s:v", default="", namespaces=NS)
                cells[cell.get("r")] = value
            result[sheet.get("name")] = {
                "cells": cells, "formulas": formulas,
                "validations": [{**v.attrib, "formula1": v.findtext("s:formula1", namespaces=NS)} for v in xml.findall("s:dataValidations/s:dataValidation", NS)],
                "panes": [p.attrib for p in xml.findall("s:sheetViews/s:sheetView/s:pane", NS)],
                "dimension": xml.find("s:dimension", NS).get("ref") if xml.find("s:dimension", NS) is not None else None,
            }
        dangerous_parts = [n for n in archive.namelist() if "vbaProject" in n or "externalLinks/" in n]
    return result, dangerous_parts


def main():
    archived = REPORT / "source/collocation_review_353.xlsx"
    archived.parent.mkdir(exist_ok=True)
    if not archived.exists():
        shutil.copyfile(INPUT, archived)
    if INPUT.exists():
        assert archived.read_bytes() == INPUT.read_bytes()
    issued, _ = load(ORIGINAL)
    returned, active = load(archived)
    changes = []
    for name in issued:
        before, after = issued[name]["cells"], returned[name]["cells"]
        for cell in sorted(before.keys() | after.keys()):
            allowed = name == "待审清单" and re.fullmatch(r"[F-J](\d+)", cell) and 6 <= int(cell[1:]) <= 358
            if not allowed and before.get(cell, "") != after.get(cell, ""):
                changes.append({"sheet": name, "cell": cell, "before": before.get(cell, ""), "after": after.get(cell, "")})
    rows, issues, duplicates = [], [], defaultdict(list)
    main_cells, context = returned["待审清单"]["cells"], returned["来源上下文"]["cells"]
    for excel_row in range(6, 359):
        vals = [main_cells.get(f"{col}{excel_row}", "") for col in "ABCDEFGHIJ"]
        word_id = int(vals[0])
        assert vals[0] == issued["待审清单"]["cells"][f"A{excel_row}"] == context[f"A{excel_row}"]
        en_parts = [p.strip() for p in re.split(r"[;；\r\n]+", vals[6]) if p.strip()]
        # Returned notes specify Chinese semicolons between glosses. When the
        # English is a single segment, internal Chinese punctuation stays intact.
        zh_parts = ([vals[7].strip()] if len(en_parts) == 1 and vals[7].strip() else
                    [p.strip() for p in re.split(r"[;；\r\n]+", vals[7]) if p.strip()])
        row = {
            "word_id": word_id, "excel_row": excel_row, "book_id": int(context[f"B{excel_row}"]),
            "word": vals[1], "meaning": vals[2], "usage_pattern_original": vals[3],
            "prior_concern": vals[4], "decision": vals[5], "usage_pattern_after": vals[6] or None,
            "zh_raw": vals[7], "rationale": vals[8], "confidence": vals[9],
            "source_sha256": context[f"K{excel_row}"], "en_parts": en_parts, "zh_parts": zh_parts,
            "glosses": [{"en": en, "zh": zh} for en, zh in zip(en_parts, zh_parts)],
        }
        assert row["decision"] in DECISIONS, row
        assert row["confidence"] in ("高", "中", "低"), row
        assert row["rationale"], row
        if row["decision"] == DECISIONS[0] and vals[3] != vals[6]:
            issues.append({"word_id": word_id, "issue": "keep-English changed"})
        if row["decision"] in DECISIONS[:2]:
            if len(en_parts) != len(zh_parts) or not en_parts:
                issues.append({"word_id": word_id, "issue": "segment count mismatch", "en_count": len(en_parts), "zh_count": len(zh_parts)})
            if any(not re.search(r"[\u3400-\u9fff]", p) or len(p) > 160 or any(ord(c) < 32 for c in p) for p in zh_parts):
                issues.append({"word_id": word_id, "issue": "Chinese format invalid"})
        elif vals[6] or vals[7]:
            issues.append({"word_id": word_id, "issue": "deferred/deleted suggestion not blank"})
        rows.append(row)
        duplicates[row["source_sha256"]].append(row)
    assert len(rows) == len({r["word_id"] for r in rows}) == 353
    counts = dict(Counter(r["decision"] for r in rows))
    confidence = {d: dict(Counter(r["confidence"] for r in rows if r["decision"] == d)) for d in DECISIONS}
    duplicate_groups = [{"ids": [r["word_id"] for r in group], "same_decision": len({r["decision"] for r in group}) == 1, "same_glosses": len({json.dumps(r["glosses"], ensure_ascii=False) for r in group}) == 1} for group in duplicates.values() if len(group) > 1]
    summary = {
        "input_sha256": hashlib.sha256(archived.read_bytes()).hexdigest(),
        "issued_sha256": hashlib.sha256(ORIGINAL.read_bytes()).hexdigest(),
        "sheets": {name: {k: v for k, v in data.items() if k != "cells"} for name, data in returned.items()},
        "rows": len(rows), "counts": counts, "confidence": confidence,
        "unapproved_source_changes": changes, "contract_issues": issues, "duplicate_sources": duplicate_groups,
        "macro_or_external_link_parts": active,
        "claude_note_cells": returned.get("审阅说明", {}).get("cells", {}),
        "scope": "Workbook data and local sources only. No production access or mutation.",
    }
    (REPORT / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    (REPORT / "structural-verification.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("sheets", "claude_note_cells")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
