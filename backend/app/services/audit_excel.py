"""Export only the selected owner's event metadata as typed Excel cells."""
from datetime import timezone
from io import BytesIO

from xlsxwriter import Workbook


def outcome(kind):
    if kind.startswith(("web_preview_", "inspection_", "risk_preview")):
        return "Preview only"
    if kind.startswith(("consent_denied_", "web_blocked_", "metadata_blocked_", "protected_read_blocked")):
        return "Blocked"
    if kind.startswith("planner_proposed_"):
        return "Proposed"
    if kind.startswith("privacy_") and kind != "privacy_policy_updated":
        return "Detected"
    return {
        "consent_requested": "Pending at request",
        "consent_approved": "Approved",
        "consent_rejected": "Rejected",
        "consent_revoked": "Revoked",
        "web_dispatch": "Dispatched",
        "web_outcome_unknown": "Unknown",
        "login_failed": "Failed",
        "refresh_replay": "Blocked",
        "planner_stopped": "Stopped",
        "planner_unavailable": "Unavailable",
        "planner_started": "Started",
        "task_started": "Started",
        "prompt_injection_signal": "Detected",
    }.get(kind, "Completed" if kind in {
        "login", "logout", "registered", "authorized_metadata_read", "web_completed",
        "memory_store", "memory_retrieve", "messages_send", "messages_receive",
        "task_completed", "audit_export_generated",
    } else "Recorded")


def workbook(rows):
    stream = BytesIO()
    with Workbook(stream, {"in_memory": True, "strings_to_formulas": False,
                           "strings_to_urls": False}) as book:
        sheet = book.add_worksheet("Audit log")
        sheet.freeze_panes(1, 2)
        sheet.hide_gridlines(2)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        sheet.repeat_rows(0)
        sheet.set_row(0, 25)
        header = book.add_format({"bold": True, "font_color": "white", "bg_color": "#343061",
                                  "valign": "vcenter"})
        names = ("Sequence", "Date and time (UTC)", "Action", "Outcome", "Severity", "Agent ID", "Event ID")
        for col, width in enumerate((13, 25, 46, 23, 14, 40, 40)):
            sheet.set_column(col, col, width)
            sheet.write_string(0, col, names[col], header)
        styles = []
        for shade in ("#FFFFFF", "#F0F2FA"):
            fmt = {"bg_color": shade, "font_color": "#21283F"}
            styles.append((book.add_format(fmt), book.add_format({**fmt, "num_format":"yyyy-mm-dd hh:mm:ss"})))
        for i, row in enumerate(rows, 1):
            body, date_fmt = styles[i % 2]
            sheet.write_number(i, 0, row.sequence, body)
            sheet.write_datetime(i, 1, row.created_at.astimezone(timezone.utc).replace(tzinfo=None), date_fmt)
            for col, value in enumerate((row.kind.replace("_", " ").capitalize(), outcome(row.kind),
                                         row.severity.title(), str(row.agent_id or ""), str(row.id)), 2):
                sheet.write_string(i, col, value, body)
        sheet.autofilter(0, 0, len(rows), len(names)-1)
    return stream.getvalue()

