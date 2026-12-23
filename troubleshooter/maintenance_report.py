"""A maintenance report: what was found and done after a fault, like closing a work order.

Part of it is filled in from the search (equipment, fault, manual sections used) and the
rest by the engineer after the repair.
"""

from dataclasses import dataclass, field
from datetime import datetime

RESULTS = ("Fixed", "Temporary fix", "Escalated", "Not fixed")

# Screen labels for the fields the engineer must fill in.
REQUIRED_FIELDS = {
    "engineer": "Engineer name",
    "asset_id": "Site, line and robot ID",
    "root_cause": "Root cause found",
    "actions_taken": "Actions taken",
}


@dataclass(frozen=True)
class ManualSource:
    """A manual section that was used, with everything needed to find it again."""

    number: str
    title: str
    page: str
    document: str  # document ID and revision, e.g. "3HAC020738-001 Rev K"


@dataclass
class MaintenanceReport:
    # Filled in from the search
    reported_at: datetime  # local time with its UTC offset, so shifts in any country line up
    manufacturer: str
    equipment_type: str
    controller_model: str
    error_code: str
    fault_description: str
    # Filled in by the engineer
    engineer: str
    asset_id: str
    root_cause: str
    actions_taken: str
    result: str
    downtime_minutes: int
    parts_replaced: str = ""  # one part per line, e.g. "3HAC12345-1 x 1"
    follow_up: str = ""
    # Filled in from the search
    sources: list[ManualSource] = field(default_factory=list)
    ai_answer_shown: bool = False

    @property
    def report_id(self) -> str:
        """A readable ID from the date and time, e.g. MR-20261223-141502."""
        return f"MR-{self.reported_at:%Y%m%d-%H%M%S}"


def report_problems(report: MaintenanceReport) -> list[str]:
    """Everything that must be fixed before the report can be saved, in plain words."""
    problems = [
        f"{label} is missing."
        for name, label in REQUIRED_FIELDS.items()
        if not getattr(report, name).strip()
    ]
    if not report.manufacturer.strip() or not report.equipment_type.strip():
        problems.append("Manufacturer and equipment type are missing.")
    if not report.error_code.strip() and not report.fault_description.strip():
        problems.append("Error code or fault description is missing.")
    if report.result not in RESULTS:
        problems.append(f"Result must be one of: {', '.join(RESULTS)}.")
    elif report.result != "Fixed" and not report.follow_up.strip():
        problems.append("Follow-up needed is required when the result is not Fixed.")
    if report.downtime_minutes < 0:
        problems.append("Downtime must be 0 minutes or more.")
    return problems
