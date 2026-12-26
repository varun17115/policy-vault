from datetime import date, datetime
from decimal import Decimal
import io
import re
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill
import xlrd

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_excel_cell(val: Any) -> Any:
    """Prevent Excel formula injection (CSV/XLSX injection) on untrusted string values."""
    if val is None:
        return ""
    if isinstance(val, (int, float, Decimal, date, datetime)):
        return val
    s = str(val)
    if s and s[0] in FORMULA_PREFIXES:
        return "'" + s
    return s


def read_excel_rows(filename: str, data: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    """Read .xlsx or .xls into (headers, list_of_row_dicts)."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext == "xlsx":
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        raw_headers = next(rows_iter, None)
        if not raw_headers:
            wb.close()
            return [], []
        headers = [str(h).strip() if h is not None else f"Column_{i+1}" for i, h in enumerate(raw_headers)]
        rows: list[dict[str, Any]] = []
        for r in rows_iter:
            if not any(v is not None and str(v).strip() != "" for v in r):
                continue
            row_dict = {
                headers[i]: (r[i].isoformat() if isinstance(r[i], (date, datetime)) else r[i])
                for i in range(min(len(headers), len(r)))
            }
            rows.append(row_dict)
        wb.close()
        return headers, rows

    if ext == "xls":
        book = xlrd.open_workbook(file_contents=data)
        sheet = book.sheet_by_index(0)
        if sheet.nrows < 1:
            return [], []
        headers = [str(sheet.cell_value(0, c)).strip() or f"Column_{c+1}" for c in range(sheet.ncols)]
        rows = []
        for r_idx in range(1, sheet.nrows):
            vals = [sheet.cell_value(r_idx, c) for c in range(sheet.ncols)]
            if not any(v is not None and str(v).strip() != "" for v in vals):
                continue
            row_dict = {}
            for c_idx in range(sheet.ncols):
                cell = sheet.cell(r_idx, c_idx)
                val = cell.value
                if cell.ctype == xlrd.XL_CELL_DATE:
                    dt = xlrd.xldate_as_datetime(val, book.datemode)
                    val = dt.date().isoformat()
                row_dict[headers[c_idx]] = val
            rows.append(row_dict)
        return headers, rows

    raise ValueError("Unsupported Excel format. Only .xlsx and .xls are supported.")


def parse_excel_date(val: Any) -> date | None:
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def parse_excel_decimal(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float, Decimal)):
        return round(float(val), 2)
    cleaned = re.sub(r"[₹$,\s]", "", str(val))
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def build_policies_workbook(rows: list[dict[str, Any]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Policies"

    headers = [
        "Policy Number",
        "Customer Name",
        "Mobile Number",
        "Vehicle Registration Number",
        "Engine Number",
        "Chassis Number",
        "Insurance Company",
        "Policy Category",
        "Policy Start Date",
        "Policy Expiry Date",
        "Premium",
        "Policy Status",
        "Uploaded By",
        "Created Date",
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color="1E40AF", end_color="1E40AF", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for r_idx, item in enumerate(rows, start=2):
        vals = [
            sanitize_excel_cell(item.get("policy_number")),
            sanitize_excel_cell(item.get("policyholder_name")),
            sanitize_excel_cell(item.get("mobile_number")),
            sanitize_excel_cell(item.get("vehicle_reg")),
            sanitize_excel_cell(item.get("engine_number")),
            sanitize_excel_cell(item.get("chassis_number")),
            sanitize_excel_cell(item.get("insurer_name")),
            sanitize_excel_cell(item.get("category_name")),
            item.get("start_date") or "",
            item.get("expiry_date") or "",
            float(item["total_premium"]) if item.get("total_premium") is not None else "",
            sanitize_excel_cell(item.get("policy_status")),
            sanitize_excel_cell(item.get("uploaded_by_name")),
            item.get("created_at") or "",
        ]
        ws.append(vals)
        if item.get("total_premium") is not None:
            ws.cell(row=r_idx, column=11).number_format = "₹#,##0.00"
        if isinstance(item.get("start_date"), date):
            ws.cell(row=r_idx, column=9).number_format = "yyyy-mm-dd"
        if isinstance(item.get("expiry_date"), date):
            ws.cell(row=r_idx, column=10).number_format = "yyyy-mm-dd"
        if isinstance(item.get("created_at"), datetime):
            ws.cell(row=r_idx, column=14).number_format = "yyyy-mm-dd hh:mm"

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

    out = io.BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()


def build_reconciliation_workbook(rows: list[dict[str, Any]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Reconciliation Report"
    headers = [
        "Row #",
        "Tracker Status",
        "Policy Number",
        "Customer Name",
        "Vehicle Registration",
        "Mismatch / Error Details",
    ]
    ws.append(headers)
    for r in rows:
        ws.append([
            r["row_number"],
            sanitize_excel_cell(r["tracker_status"]),
            sanitize_excel_cell(r.get("policy_number")),
            sanitize_excel_cell(r.get("policyholder_name")),
            sanitize_excel_cell(r.get("vehicle_reg")),
            sanitize_excel_cell(r.get("details")),
        ])
    out = io.BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()
