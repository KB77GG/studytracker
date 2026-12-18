"""Preview of the proposed C1 fix (d0/C1_FIX_PROPOSAL.md), applied as an in-process patch.

NOT a product change: nothing under services/ or api/ is edited. It lets D0.1 show, before
the fix is written, that the proposal makes the legacy mini program contract pass again and
the compatibility baseline clean, and that the C1 tests notice the fix (their expectedFailure
markers turn into "unexpected success" and must then be removed).

Proposal, in short: attempt summaries keep main's ``wrong_count`` (blanks included) and add
``answered_wrong_count``; detailed attempts keep main's ``wrong_details`` (every non-correct
row, blanks included, main's status labels), add ``order`` / ``is_blank`` to each row and
an additive ``blank_details`` list for the web page. ``blank_count`` stays additive.
"""

from __future__ import annotations


def apply():
    import api.miniprogram as miniprogram
    import api.practice_history as practice_history
    import services.practice_attempt_reporting as reporting

    candidate_summary = reporting._attempt_summary

    def _attempt_summary(number, row, *, latest_number):
        summary = candidate_summary(number, row, latest_number=latest_number)
        blank = int(summary.get("blank_count") or 0)
        summary["wrong_count"] = max(0, summary["total_count"] - summary["correct_count"])
        summary["answered_wrong_count"] = max(0, summary["wrong_count"] - blank)
        return summary

    def build_detailed_attempt_history(submission, snapshots, *, kind):
        overview = reporting.build_attempt_overview(submission, snapshots, kind=kind)
        summaries = {int(a["attempt_number"]): a for a in overview["attempts"]}
        detailed = []
        for number, row in reporting.retained_attempt_records(submission, snapshots, kind=kind):
            summary = dict(summaries.get(number) or {})
            if not summary:
                continue
            details = reporting.attempt_wrong_answer_details(row)
            for index, detail in enumerate(details):
                detail["order"] = index
                detail["is_blank"] = detail["student_answer"] == "未作答"
            summary["wrong_details"] = details  # main's contract: blanks included
            summary["blank_details"] = [
                dict(d, status="blank", status_label="未作答") for d in details if d["is_blank"]
            ]
            detailed.append(summary)
        overview["attempts"] = detailed
        return overview

    reporting._attempt_summary = _attempt_summary
    for module in (reporting, miniprogram, practice_history):
        module.build_detailed_attempt_history = build_detailed_attempt_history
