"""Keep every saved maintenance report on this machine, and find earlier ones for a fault.

The history is the plant's own experience: next time the same fault comes up, the engineer
sees what was found and done before, next to what the manual says.

Reports are saved one per line (JSON Lines) in data/reports/, which is kept out of Git
because it holds the site's own records.
"""

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from troubleshooter.maintenance_report import MaintenanceReport, ManualSource
from troubleshooter.search import normalize

HISTORY_FILE = Path(__file__).parent.parent / "data" / "reports" / "report_history.jsonl"


def report_to_record(report: MaintenanceReport) -> dict:
    """The report as plain values that JSON can store."""
    record = asdict(report)
    record["reported_at"] = report.reported_at.isoformat()  # keeps the UTC offset
    record["report_id"] = report.report_id
    return record


def record_to_report(record: dict) -> MaintenanceReport:
    """Rebuild a report from a stored record."""
    values = {key: value for key, value in record.items() if key != "report_id"}
    values["reported_at"] = datetime.fromisoformat(values["reported_at"])
    values["sources"] = [ManualSource(**source) for source in values.get("sources", [])]
    return MaintenanceReport(**values)


def save_report(report: MaintenanceReport, path: Path = HISTORY_FILE) -> None:
    """Add the report to the end of the history file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(report_to_record(report), ensure_ascii=False) + "\n")


def load_reports(path: Path = HISTORY_FILE) -> tuple[list[MaintenanceReport], int]:
    """All saved reports, and how many lines could not be read.

    A damaged line (for example from editing the file by hand) is skipped and counted,
    so one bad line never stops the app.
    """
    if not path.exists():
        return [], 0
    reports, unreadable = [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            reports.append(record_to_report(json.loads(line)))
        except (ValueError, TypeError, KeyError):
            unreadable += 1
    return reports, unreadable


def fault_codes(report: MaintenanceReport) -> set[str]:
    """The report's error code and the numbers of the manual sections it used."""
    return {normalize(report.error_code)} | {normalize(s.number) for s in report.sources}


def related_reports(
    reports: list[MaintenanceReport], manufacturer: str, equipment_type: str, codes: set[str]
) -> list[MaintenanceReport]:
    """Earlier reports for the same equipment and the same fault, newest first.

    A report is related when its error code, or one of the manual sections it used,
    is among the codes, for example the error code entered and the sections found.
    """
    codes = {normalize(code) for code in codes if code.strip()}
    related = [
        report
        for report in reports
        if normalize(report.manufacturer) == normalize(manufacturer)
        and normalize(report.equipment_type) == normalize(equipment_type)
        and fault_codes(report) & codes
    ]
    return sorted(related, key=lambda report: report.reported_at, reverse=True)
