import csv
import io
from calendar import month_name
from datetime import date
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone

from analytics.anomaly_detector import detect_anomalies
from analytics.services import get_dashboard_data, money, next_month_start
from budgets.services import get_budget_alerts
from expenses.models import Expense, ExpenseCategory, PaymentMethod

from .health_score import compute_financial_health_score
from .recurring import detect_recurring_expenses

ZERO = Decimal("0.00")


def _safe_csv_cell(value):
    text = str(value or "")
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def build_expenses_csv(
    user,
    year=None,
    month=None,
    category=None,
    payment_method=None,
    date_from=None,
    date_to=None,
    search=None,
):
    """Export filtered user expenses as RFC-4180 CSV with formula-injection protection."""
    queryset = Expense.objects.filter(user=user)

    if year and month:
        start = date(year, month, 1)
        end = next_month_start(year, month)
        queryset = queryset.filter(expense_date__gte=start, expense_date__lt=end)
    elif year:
        queryset = queryset.filter(expense_date__year=year)

    if category:
        queryset = queryset.filter(category=category)
    if payment_method:
        queryset = queryset.filter(payment_method=payment_method)
    if date_from:
        queryset = queryset.filter(expense_date__gte=date_from)
    if date_to:
        queryset = queryset.filter(expense_date__lte=date_to)
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(merchant_name__icontains=search)
        )

    queryset = queryset.order_by("-expense_date", "-id")

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Date",
            "Title",
            "Merchant",
            "Category",
            "Payment Method",
            "Amount (INR)",
            "Description",
        ]
    )

    for exp in queryset:
        writer.writerow(
            [
                exp.expense_date.isoformat(),
                _safe_csv_cell(exp.title),
                _safe_csv_cell(exp.merchant_name),
                ExpenseCategory(exp.category).label,
                PaymentMethod(exp.payment_method).label,
                money(exp.amount),
                _safe_csv_cell(exp.description),
            ]
        )

    if year and month:
        filename = f"monevia-expenses-{year}-{month:02d}.csv"
    elif year:
        filename = f"monevia-expenses-{year}.csv"
    else:
        filename = "monevia-expenses.csv"

    return buf.getvalue(), filename


def build_monthly_report_data(user, year=None, month=None, reference_date=None):
    """Assemble full monthly report payload combining statement, health score, recurring & alerts."""
    today = reference_date or timezone.localdate()
    year = year or today.year
    month = month or today.month

    dashboard = get_dashboard_data(user, year=year, month=month)
    health = compute_financial_health_score(user, year=year, month=month, reference_date=today)
    alerts = get_budget_alerts(user, year=year, month=month)
    anomalies = detect_anomalies(user, year=year, month=month, reference_date=today)
    recurring = detect_recurring_expenses(user, reference_date=today)

    start = date(year, month, 1)
    end = next_month_start(year, month)
    transactions = list(
        Expense.objects.filter(
            user=user,
            expense_date__gte=start,
            expense_date__lt=end,
        ).order_by("-expense_date", "-id")[:25]
    )

    return {
        "period": {
            "year": year,
            "month": month,
            "label": f"{month_name[month]} {year}",
        },
        "generated_on": today.isoformat(),
        "summary": {
            "total_expenses": dashboard["monthly_expenses"],
            "monthly_income": dashboard["monthly_income"],
            "monthly_budget": dashboard["monthly_budget"],
            "remaining_budget": dashboard["remaining_budget"],
            "savings_amount": dashboard["savings_amount"],
            "spending_percent": dashboard["spending_percent"],
            "previous_month": dashboard["previous_month"],
        },
        "health_score": health,
        "budget_alerts": alerts["alerts"],
        "anomaly_summary": anomalies["summary"],
        "recurring_summary": {
            "recurring_count": recurring["recurring_count"],
            "estimated_monthly_total": recurring["estimated_monthly_total"],
            "items": recurring["items"][:8],
        },
        "category_breakdown": dashboard["category_spending"],
        "top_transactions": [
            {
                "date": tx.expense_date.isoformat(),
                "title": tx.title,
                "category_label": ExpenseCategory(tx.category).label,
                "amount": money(tx.amount),
            }
            for tx in transactions
        ],
    }


def _pdf_escape(text):
    ascii_text = (
        str(text)
        .replace("₹", "INR ")
        .encode("latin-1", errors="replace")
        .decode("latin-1")
    )
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_monthly_pdf_bytes(report_data, account_label=""):
    """Render a clean, valid PDF 1.4 financial report with zero external C/native deps."""
    lines = []
    period_label = report_data["period"]["label"]
    summary = report_data["summary"]
    health = report_data["health_score"]
    recurring = report_data["recurring_summary"]

    lines.append(("F2", 16, f"Monevia Monthly Financial Report - {period_label}"))
    if account_label:
        lines.append(("F1", 10, f"Prepared for: {account_label}   |   Generated: {report_data['generated_on']}"))
    else:
        lines.append(("F1", 10, f"Generated on: {report_data['generated_on']}"))
    lines.append(("F1", 10, "-" * 86))

    lines.append(("F2", 12, "1. Monthly Financial Summary"))
    lines.append(("F1", 10, f"Total Spending:   INR {summary['total_expenses']}"))
    lines.append(("F1", 10, f"Monthly Income:   {'INR ' + summary['monthly_income'] if summary['monthly_income'] is not None else 'Not set'}"))
    lines.append(("F1", 10, f"Monthly Budget:   {'INR ' + summary['monthly_budget'] if summary['monthly_budget'] is not None else 'Not set'}"))
    lines.append(("F1", 10, f"Net Savings:      {'INR ' + summary['savings_amount'] if summary['savings_amount'] is not None else 'Not set'}"))
    lines.append(("F1", 10, ""))

    lines.append(("F2", 12, f"2. Financial Health Score: {health['score']}/100 (Grade {health['grade']} - {health['status']})"))
    for pillar in health["pillars"]:
        lines.append(("F1", 10, f"  - {pillar['label']}: {pillar['score']}/{pillar['max_score']} pts  |  {pillar['note']}"))
    lines.append(("F1", 10, ""))

    lines.append(("F2", 12, "3. Category Allocation"))
    cats = report_data.get("category_breakdown", [])
    if not cats:
        lines.append(("F1", 10, "  No expenses recorded in this period."))
    else:
        for cat in cats[:10]:
            share = f" ({cat['share_percent']}%)" if cat.get("share_percent") else ""
            lines.append(("F1", 10, f"  - {cat['label']:<22} INR {cat['amount']:>12}{share}"))
    lines.append(("F1", 10, ""))

    lines.append(("F2", 12, f"4. Recurring Commitments ({recurring['recurring_count']} detected, INR {recurring['estimated_monthly_total']}/mo)"))
    for item in recurring.get("items", [])[:6]:
        lines.append(("F1", 10, f"  - {item['name']} ({item['cadence_label']}): INR {item['average_amount']} (Next: {item['next_expected_date']})"))
    if not recurring.get("items"):
        lines.append(("F1", 10, "  No recurring patterns detected yet."))
    lines.append(("F1", 10, ""))

    lines.append(("F2", 12, "5. Recent Transactions (up to 15)"))
    for tx in report_data.get("top_transactions", [])[:15]:
        lines.append(("F1", 9, f"  {tx['date']}  |  {tx['title'][:32]:<32}  |  {tx['category_label'][:18]:<18}  |  INR {tx['amount']}"))

    # Split lines cleanly across pages (max ~46 lines per US Letter / A4 page)
    pages = []
    cur_page = []
    for entry in lines:
        cur_page.append(entry)
        if len(cur_page) >= 44:
            pages.append(cur_page)
            cur_page = []
    if cur_page or not pages:
        pages.append(cur_page)

    # Build PDF objects cleanly with exact byte offsets
    objects = []
    # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_obj_ids = []
    extra_objs = []
    next_id = 5
    for page_lines in pages:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        stream_cmds = ["BT\n"]
        y = 752
        for font_name, size, txt in page_lines:
            stream_cmds.append(f"/{font_name} {size} Tf\n")
            stream_cmds.append(f"1 0 0 1 48 {y} Tm\n")
            stream_cmds.append(f"({_pdf_escape(txt)}) Tj\n")
            y -= (size + 5)
        stream_cmds.append("ET\n")
        stream_bytes = "".join(stream_cmds).encode("latin-1")

        page_obj = (
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
        ).encode("latin-1")
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"endstream\nendobj\n"
        )
        extra_objs.extend([page_obj, content_obj])

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")
    objects.extend(extra_objs)

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf)
