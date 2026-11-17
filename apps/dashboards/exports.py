"""PDF (WeasyPrint) & Excel (openpyxl) export generators under Grading Firewall."""

import html
import io

from django.core.exceptions import PermissionDenied
from openpyxl import Workbook

from apps.accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_HOD
from apps.common.permissions import user_has_any_role
from apps.dashboards.pdf_renderer import render_html_to_pdf
from apps.dashboards.permissions import (
    DEPARTMENT_STAFF_ROLES,
    SPONSOR_DASHBOARD_ROLES,
    VARIANCE_ALLOWED_ROLES,
    is_external_sponsor,
)
from apps.dashboards.selectors import (
    get_department_progress_metrics,
    get_examiner_variance_metrics,
    get_project_outcomes_metrics,
    get_sponsor_financial_metrics,
    get_supervisor_load_metrics,
)
from apps.sponsors.services import get_sponsor_for_user


def generate_evaluation_summary_pdf(*, institution_id, user) -> bytes:
    """Evaluation Summary PDF strictly barred from External Sponsors and Students."""
    if is_external_sponsor(user) or not user_has_any_role(user, DEPARTMENT_STAFF_ROLES):
        raise PermissionDenied("External sponsors and students cannot export evaluation reports.")

    dept = get_department_progress_metrics(institution_id=institution_id)
    include_variance = user_has_any_role(user, (ROLE_COORDINATOR, ROLE_HOD, ROLE_ADMIN))
    variance = (
        get_examiner_variance_metrics(institution_id=institution_id) if include_variance else None
    )

    lines = [
        f"Projects: {dept['total_projects']} | Milestones: "
        f"{dept['completed_milestones']}/{dept['total_milestones']} "
        f"({dept['completion_rate_pct']}%)"
    ]
    rows_html = ""
    if variance is not None:
        lines.append(
            f"Final Evaluations: {variance['total_final_evaluations']} | "
            f"Mean Score: {variance['overall_mean_score']}"
        )
        for ex in variance["examiners"]:
            lines.append(
                f"Examiner {ex['examiner_name']}: mean={ex['mean_score']} "
                f"stddev={ex['stddev']} dev={ex['deviation_from_overall_mean']}"
            )
            rows_html += (
                f"<tr><td>{html.escape(ex['examiner_name'])}</td>"
                f"<td>{ex['evaluation_count']}</td>"
                f"<td>{ex['mean_score']}</td>"
                f"<td>{ex['stddev']}</td>"
                f"<td>{ex['deviation_from_overall_mean']}</td></tr>"
            )

    html_doc = (
        "<!DOCTYPE html><html><body>"
        "<h1>Evaluation Summary Report</h1>"
        f"<p>Projects: {dept['total_projects']} | Completion: {dept['completion_rate_pct']}%</p>"
        "<table><thead><tr><th>Examiner</th><th>Count</th><th>Mean</th>"
        "<th>StdDev</th><th>Deviation</th></tr></thead>"
        f"<tbody>{rows_html}</tbody></table></body></html>"
    )
    return render_html_to_pdf(
        html_doc,
        title="CapStoneMgmt Evaluation Summary Report",
        lines=lines,
    )


def generate_sponsor_progress_digest_pdf(*, institution_id, user) -> bytes:
    """Grading-Firewall-safe Progress Digest PDF (zero scores, rubrics, or variance)."""
    if not user_has_any_role(user, SPONSOR_DASHBOARD_ROLES):
        raise PermissionDenied("Not authorized to download sponsor progress digest.")

    sponsor = get_sponsor_for_user(user) if is_external_sponsor(user) else None
    dept = get_department_progress_metrics(institution_id=institution_id)
    fin = get_sponsor_financial_metrics(
        institution_id=institution_id,
        sponsor_id=sponsor.id if sponsor is not None else None,
    )
    outcomes = get_project_outcomes_metrics(institution_id=institution_id)

    lines = [
        f"Total Active Projects: {dept['total_projects']}",
        f"Milestone Completion: {dept['completion_rate_pct']}% "
        f"({dept['completed_milestones']}/{dept['total_milestones']})",
        f"Sponsors: {fin['verified_sponsors']} | Committed: {fin['total_committed_amount']} "
        f"| Paid: {fin['paid_amount']}",
        f"Archived: {outcomes['total_archived']} ({outcomes['public_showcase_count']} public)",
    ]
    dept_html = "".join(
        f"<li>{html.escape(d['department'])}: {d['project_count']} projects "
        f"({d['completion_rate_pct']}% complete)</li>"
        for d in dept["departments"]
    )
    html_doc = (
        "<!DOCTYPE html><html><body>"
        "<h1>Sponsored Capstone Progress Digest</h1>"
        f"<p>Milestone Completion: {dept['completion_rate_pct']}%</p>"
        f"<p>Committed: {fin['total_committed_amount']} | Paid: {fin['paid_amount']}</p>"
        f"<ul>{dept_html}</ul></body></html>"
    )
    return render_html_to_pdf(
        html_doc,
        title="CapStoneMgmt Sponsored Progress Digest",
        lines=lines,
    )


def generate_institution_excel_workbook(*, institution_id, user) -> bytes:
    """Exports Department Progress, Load, Financials, and (Coordinator/HoD only) Variance."""
    if not user_has_any_role(user, (*DEPARTMENT_STAFF_ROLES, *SPONSOR_DASHBOARD_ROLES)):
        raise PermissionDenied("Insufficient permissions for Excel export.")

    is_sponsor = is_external_sponsor(user)
    sponsor = get_sponsor_for_user(user) if is_sponsor else None

    wb = Workbook()
    ws_dept = wb.active
    ws_dept.title = "Department Progress"
    ws_dept.append(
        ["Department", "Projects", "Total Milestones", "Completed", "Overdue", "Completion %"]
    )
    dept_metrics = get_department_progress_metrics(institution_id=institution_id)
    for row in dept_metrics["departments"]:
        ws_dept.append(
            [
                row["department"],
                row["project_count"],
                row["total_milestones"],
                row["completed_milestones"],
                row["overdue_milestones"],
                row["completion_rate_pct"],
            ]
        )

    ws_fin = wb.create_sheet("Sponsorship Financials")
    fin = get_sponsor_financial_metrics(
        institution_id=institution_id,
        sponsor_id=sponsor.id if sponsor is not None else None,
    )
    ws_fin.append(["Metric", "Value"])
    for key, val in fin.items():
        ws_fin.append([key, val])

    if not is_sponsor:
        ws_sup = wb.create_sheet("Supervisor Load")
        ws_sup.append(
            ["Supervisor", "Department", "Active Projects", "Max Slots", "Meetings Logged"]
        )
        for sup in get_supervisor_load_metrics(institution_id=institution_id):
            ws_sup.append(
                [
                    sup["full_name"],
                    sup["department"],
                    sup["active_projects"],
                    sup["max_slots"],
                    sup["meeting_count"],
                ]
            )

    # Examiner Variance sheet is STRICTLY restricted to Coordinator / HoD / Admin
    if not is_sponsor and user_has_any_role(user, VARIANCE_ALLOWED_ROLES):
        ws_var = wb.create_sheet("Examiner Variance")
        ws_var.append(
            ["Examiner", "Evaluations", "Mean", "Min", "Max", "StdDev", "Deviation From Mean"]
        )
        var = get_examiner_variance_metrics(institution_id=institution_id)
        for ex in var["examiners"]:
            ws_var.append(
                [
                    ex["examiner_name"],
                    ex["evaluation_count"],
                    ex["mean_score"],
                    ex["min_score"],
                    ex["max_score"],
                    ex["stddev"],
                    ex["deviation_from_overall_mean"],
                ]
            )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
