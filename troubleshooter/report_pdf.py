"""Turn a maintenance report into a PDF to download, share or print."""

from datetime import datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from troubleshooter.maintenance_report import MaintenanceReport

FONT = "helvetica"
LABEL_WIDTH = 50  # mm, the left column of each section

# The PDF's built-in font can only draw Western European (Latin-1) characters. These common
# symbols, often pasted from emails or phones, get plain stand-ins; anything else becomes "?".
PLAIN_STAND_INS = str.maketrans({
    "\u2013": "-", "\u2014": "-", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2026": "...", "\u2192": "->", "\u2022": "-", "\u2265": ">=", "\u2264": "<=",
    "\u00a0": " ",
})


def pdf_safe(text: str) -> str:
    """Text the PDF's built-in font can draw."""
    return text.translate(PLAIN_STAND_INS).encode("latin-1", errors="replace").decode("latin-1")


def format_time(moment: datetime) -> str:
    """For example "23 Dec 2026, 14:15 (UTC+05:30)"."""
    text = f"{moment:%d %b %Y, %H:%M}"
    offset = moment.strftime("%z")  # e.g. +0530, or "" when the time has no zone
    return f"{text} (UTC{offset[:3]}:{offset[3:]})" if offset else text


class ReportPDF(FPDF):
    """A4 pages with a short reminder and the page number at the bottom."""

    def footer(self):
        self.set_y(-15)
        self.set_font(FONT, "I", 8)
        self.cell(0, 10, "Industrial Troubleshooting Assistant. Check every step against the "
                  f"manual and follow site safety procedures.   Page {self.page_no()}/{{nb}}",
                  align="C")


def _heading(pdf: FPDF, text: str) -> None:
    pdf.ln(3)
    pdf.set_font(FONT, "B", 12)
    pdf.cell(0, 8, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _rows(pdf: FPDF, rows: list[tuple[str, str]]) -> None:
    """Bold labels on the left, values wrapped on the right.

    A long value simply continues on the next page, which a table row cannot do.
    """
    for label, value in rows:
        pdf.set_font(FONT, "B", 10)
        pdf.cell(LABEL_WIDTH, 6, pdf_safe(label))
        pdf.set_font(FONT, size=10)
        pdf.multi_cell(0, 6, pdf_safe(value), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def report_pdf(report: MaintenanceReport) -> bytes:
    """The report as a PDF file, ready to save or download."""
    pdf = ReportPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    pdf.set_font(FONT, "B", 16)
    pdf.cell(0, 10, f"Maintenance report {report.report_id}",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font(FONT, size=10)
    pdf.cell(0, 6, format_time(report.reported_at), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    _heading(pdf, "Equipment")
    _rows(pdf, [
        ("Site, line and robot", report.asset_id),
        ("Manufacturer", report.manufacturer),
        ("Equipment type", report.equipment_type),
        ("Controller model", report.controller_model or "Not given"),
    ])

    _heading(pdf, "Fault")
    _rows(pdf, [
        ("Error code", report.error_code or "None shown"),
        ("Description", report.fault_description or "Not given"),
    ])

    _heading(pdf, "Diagnosis and repair")
    _rows(pdf, [
        ("Root cause found", report.root_cause),
        ("Actions taken", report.actions_taken),
        ("Parts replaced", report.parts_replaced or "None"),
        ("Downtime", f"{report.downtime_minutes} minutes"),
        ("Result", report.result),
        ("Follow-up needed", report.follow_up or "None"),
    ])

    _heading(pdf, "Manual sections used")
    if report.sources:
        _rows(pdf, [
            (source.number, f"{source.title}, page {source.page} ({source.document})")
            for source in report.sources
        ])
    else:
        pdf.set_font(FONT, size=10)
        pdf.cell(0, 6, "None", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font(FONT, size=10)
    pdf.cell(0, 8, f"AI answer shown to the engineer: {'Yes' if report.ai_answer_shown else 'No'}",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(10)
    pdf.cell(0, 6, pdf_safe(f"Engineer: {report.engineer}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(6)
    pdf.cell(0, 6, "Signature: ______________________________     Date: _______________",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    return bytes(pdf.output())
