"""
Attendance Analytics Service
============================
Computes weekly, monthly, and yearly attendance performance metrics,
Late vs On-Time trends, department-wise breakdowns, low-attendance (<75%)
alerts, and formatted Excel (.xlsx) & Visual HTML/PDF report generation.
"""

import calendar
import html as html_lib
import io
from collections import defaultdict
from datetime import date, datetime, timedelta

from database.models import Attendance, Student, get_session


PRESENT_STATUSES = ("on_time", "late", "present")
ON_TIME_STATUSES = ("on_time", "present")
TRACKED_STATUSES = ("on_time", "late", "present", "absent")
LOW_ATTENDANCE_THRESHOLD = 75.0


def _parse_ref_date(date_str: str | None) -> date:
    if date_str:
        try:
            return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            pass
    return datetime.now().date()


def _shift_month(ref: date, delta_months: int) -> date:
    month_idx = (ref.year * 12 + (ref.month - 1)) + delta_months
    year, zero_month = divmod(month_idx, 12)
    month = zero_month + 1
    day = min(ref.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _resolve_period_bounds(period: str, ref: date) -> dict:
    """Return start/end dates, navigation targets, human label, and bucket definitions."""
    p = (period or "week").strip().lower()
    if p not in ("week", "month", "year"):
        p = "week"

    if p == "week":
        start = ref - timedelta(days=ref.weekday())  # Monday
        end = start + timedelta(days=6)              # Sunday
        prev_d = start - timedelta(days=7)
        next_d = start + timedelta(days=7)
        if start.month == end.month and start.year == end.year:
            label = f"{start.strftime('%d')} - {end.strftime('%d %b %Y')}"
        elif start.year == end.year:
            label = f"{start.strftime('%d %b')} - {end.strftime('%d %b %Y')}"
        else:
            label = f"{start.strftime('%d %b %Y')} - {end.strftime('%d %b %Y')}"

        buckets = []
        for i in range(7):
            d = start + timedelta(days=i)
            buckets.append({
                "key": d.strftime("%Y-%m-%d"),
                "label": d.strftime("%a"),
                "sub_label": d.strftime("%d %b"),
                "full_label": d.strftime("%a, %d %b %Y"),
                "date": d.strftime("%Y-%m-%d"),
                "is_sunday": d.weekday() == 6,
            })

    elif p == "month":
        days_in_month = calendar.monthrange(ref.year, ref.month)[1]
        start = date(ref.year, ref.month, 1)
        end = date(ref.year, ref.month, days_in_month)
        prev_d = _shift_month(start, -1)
        next_d = _shift_month(start, 1)
        label = start.strftime("%B %Y")

        buckets = []
        for day_num in range(1, days_in_month + 1):
            d = date(ref.year, ref.month, day_num)
            buckets.append({
                "key": d.strftime("%Y-%m-%d"),
                "label": str(day_num),
                "sub_label": d.strftime("%a"),
                "full_label": d.strftime("%a, %d %b %Y"),
                "date": d.strftime("%Y-%m-%d"),
                "is_sunday": d.weekday() == 6,
            })

    else:  # year
        start = date(ref.year, 1, 1)
        end = date(ref.year, 12, 31)
        prev_d = date(ref.year - 1, 1, 1)
        next_d = date(ref.year + 1, 1, 1)
        label = str(ref.year)

        buckets = []
        for m in range(1, 13):
            m_start = date(ref.year, m, 1)
            buckets.append({
                "key": m_start.strftime("%Y-%m"),
                "label": m_start.strftime("%b"),
                "sub_label": str(ref.year),
                "full_label": m_start.strftime("%B %Y"),
                "date": m_start.strftime("%Y-%m-%d"),
                "is_sunday": False,
            })

    return {
        "period": p,
        "start": start,
        "end": end,
        "prev_date": prev_d.strftime("%Y-%m-%d"),
        "next_date": next_d.strftime("%Y-%m-%d"),
        "label": label,
        "buckets": buckets,
    }


def _pct(num: int, den: int) -> float:
    return round((num / den) * 100.0, 1) if den > 0 else 0.0


def get_analytics_data(period: str = "week", date_str: str | None = None, department: str | None = None) -> dict:
    """Aggregate attendance performance, trends, departments, and low-attendance alerts."""
    ref = _parse_ref_date(date_str)
    bounds = _resolve_period_bounds(period, ref)
    p = bounds["period"]
    start_dt = datetime.combine(bounds["start"], datetime.min.time())
    end_dt = datetime.combine(bounds["end"] + timedelta(days=1), datetime.min.time())

    dept_filter = (department or "all").strip()
    if dept_filter.lower() == "all":
        dept_filter = "all"

    session = get_session()
    try:
        active_students = (
            session.query(Student)
            .filter(Student.is_active == True)
            .order_by(Student.name.asc())
            .all()
        )
        all_departments = sorted(
            {
                (s.department or "Unassigned").strip() or "Unassigned"
                for s in active_students
            }
        )

        if dept_filter != "all":
            scoped_students = [
                s for s in active_students
                if ((s.department or "Unassigned").strip() or "Unassigned") == dept_filter
            ]
        else:
            scoped_students = active_students

        scoped_ids = {s.student_id for s in scoped_students}
        students_by_id = {s.student_id: s for s in scoped_students}

        records = (
            session.query(Attendance)
            .filter(
                Attendance.date >= start_dt,
                Attendance.date < end_dt,
                Attendance.status.in_(TRACKED_STATUSES),
            )
            .all()
        )
    finally:
        session.close()

    # Initialize buckets and accumulators
    bucket_map = {}
    for b in bounds["buckets"]:
        bucket_map[b["key"]] = {
            **b,
            "on_time": 0,
            "late": 0,
            "absent": 0,
            "present": 0,
            "total": 0,
            "attendance_rate": 0.0,
        }

    dept_stats = defaultdict(lambda: {"on_time": 0, "late": 0, "absent": 0, "student_ids": set()})
    for s in scoped_students:
        d_name = (s.department or "Unassigned").strip() or "Unassigned"
        dept_stats[d_name]["student_ids"].add(s.student_id)

    student_counts = {
        s.student_id: {"on_time": 0, "late": 0, "absent": 0}
        for s in scoped_students
    }

    working_dates = set()
    total_on_time = 0
    total_late = 0
    total_absent = 0

    for att in records:
        if att.student_id not in scoped_ids:
            continue
        rec_date = att.date.date()
        # Exclude Sunday holiday records even if any non-no_attendance row slipped in
        if rec_date.weekday() == 6:
            continue

        status = (att.status or "").strip().lower()
        if status not in TRACKED_STATUSES:
            continue

        working_dates.add(rec_date)
        bucket_key = rec_date.strftime("%Y-%m") if p == "year" else rec_date.strftime("%Y-%m-%d")
        bucket = bucket_map.get(bucket_key)

        student = students_by_id[att.student_id]
        dept_name = (student.department or "Unassigned").strip() or "Unassigned"

        if status in ON_TIME_STATUSES:
            total_on_time += 1
            student_counts[att.student_id]["on_time"] += 1
            dept_stats[dept_name]["on_time"] += 1
            if bucket is not None:
                bucket["on_time"] += 1
        elif status == "late":
            total_late += 1
            student_counts[att.student_id]["late"] += 1
            dept_stats[dept_name]["late"] += 1
            if bucket is not None:
                bucket["late"] += 1
        elif status == "absent":
            total_absent += 1
            student_counts[att.student_id]["absent"] += 1
            dept_stats[dept_name]["absent"] += 1
            if bucket is not None:
                bucket["absent"] += 1

    trend = []
    for b in bounds["buckets"]:
        entry = bucket_map[b["key"]]
        entry["present"] = entry["on_time"] + entry["late"]
        entry["total"] = entry["present"] + entry["absent"]
        entry["attendance_rate"] = _pct(entry["present"], entry["total"])
        trend.append(entry)

    total_present = total_on_time + total_late
    total_records = total_present + total_absent

    departments_breakdown = []
    for d_name, vals in sorted(dept_stats.items(), key=lambda item: item[0].lower()):
        d_present = vals["on_time"] + vals["late"]
        d_total = d_present + vals["absent"]
        departments_breakdown.append({
            "department": d_name,
            "student_count": len(vals["student_ids"]),
            "on_time": vals["on_time"],
            "late": vals["late"],
            "absent": vals["absent"],
            "present": d_present,
            "total": d_total,
            "attendance_rate": _pct(d_present, d_total),
            "late_rate": _pct(vals["late"], d_present),
        })
    departments_breakdown.sort(key=lambda x: (-x["attendance_rate"], x["department"].lower()))

    student_standings = []
    low_attendance_students = []
    for s in scoped_students:
        c = student_counts[s.student_id]
        s_present = c["on_time"] + c["late"]
        s_total = s_present + c["absent"]
        rate = _pct(s_present, s_total)
        row = {
            "student_id": s.student_id,
            "name": s.name,
            "department": (s.department or "N/A").strip() or "N/A",
            "year": (s.year or "N/A").strip() or "N/A",
            "on_time": c["on_time"],
            "late": c["late"],
            "absent": c["absent"],
            "present": s_present,
            "total": s_total,
            "attendance_rate": rate,
            "low_attendance": (s_total > 0 and rate < LOW_ATTENDANCE_THRESHOLD),
        }
        student_standings.append(row)
        if row["low_attendance"]:
            low_attendance_students.append(row)

    low_attendance_students.sort(key=lambda x: (x["attendance_rate"], -x["absent"], x["name"].lower()))
    student_standings.sort(key=lambda x: (x["total"] == 0, -x["attendance_rate"], x["name"].lower()))

    return {
        "period": p,
        "period_label": bounds["label"],
        "reference_date": ref.strftime("%Y-%m-%d"),
        "start_date": bounds["start"].strftime("%Y-%m-%d"),
        "end_date": bounds["end"].strftime("%Y-%m-%d"),
        "prev_date": bounds["prev_date"],
        "next_date": bounds["next_date"],
        "department": dept_filter,
        "departments": all_departments,
        "threshold": LOW_ATTENDANCE_THRESHOLD,
        "summary": {
            "total_students": len(scoped_students),
            "working_days": len(working_dates),
            "total_records": total_records,
            "present": total_present,
            "on_time": total_on_time,
            "late": total_late,
            "absent": total_absent,
            "attendance_rate": _pct(total_present, total_records),
            "on_time_rate": _pct(total_on_time, total_present),
            "late_rate": _pct(total_late, total_present),
            "low_attendance_count": len(low_attendance_students),
        },
        "trend": trend,
        "departments_breakdown": departments_breakdown,
        "low_attendance_students": low_attendance_students,
        "student_standings": student_standings,
    }


DEFAULT_COLLEGE_NAME = "St.Joseph's College of Arts & Science (Autonomous) - Cuddalore"


def _auto_fit_columns(ws, min_width: int = 13, max_width: int = 42, extra_pad: int = 6):
    """Auto-fit column widths cleanly from non-merged cells so Excel never truncates or shows ###."""
    from openpyxl.utils import get_column_letter

    merged_coords = set()
    for rng in ws.merged_cells.ranges:
        for row in range(rng.min_row, rng.max_row + 1):
            for col in range(rng.min_col, rng.max_col + 1):
                merged_coords.add((row, col))

    col_widths = {}
    for row in ws.iter_rows():
        for cell in row:
            if (cell.row, cell.column) in merged_coords:
                continue
            val = "" if cell.value is None else str(cell.value)
            # Percentage floats display as '100.0%' (6 chars) rather than '0.75'
            if isinstance(cell.value, float) and cell.number_format == "0.0%":
                val = "100.0%"
            length = max((len(line) for line in val.splitlines()), default=0)
            col_widths[cell.column] = max(col_widths.get(cell.column, min_width), length + extra_pad)

    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_width, max(min_width, width))


def build_analytics_xlsx(data: dict, college_name: str = DEFAULT_COLLEGE_NAME) -> bytes:
    """Build a clean, spacious, tabular multi-sheet Excel (.xlsx) report without visual clutter."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    s = data["summary"]
    generated = datetime.now().strftime("%d %b %Y, %I:%M %p")

    # Clean, calm executive palette
    banner_fill = PatternFill("solid", fgColor="1E293B")
    meta_fill = PatternFill("solid", fgColor="F1F5F9")
    tbl_hdr_fill = PatternFill("solid", fgColor="334155")
    zebra_fill = PatternFill("solid", fgColor="F8FAFC")
    white_fill = PatternFill("solid", fgColor="FFFFFF")
    total_fill = PatternFill("solid", fgColor="E2E8F0")
    green_fill = PatternFill("solid", fgColor="DCFCE7")
    amber_fill = PatternFill("solid", fgColor="FEF3C7")
    red_fill = PatternFill("solid", fgColor="FEE2E2")
    gray_fill = PatternFill("solid", fgColor="F1F5F9")

    title_font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    meta_font = Font(name="Calibri", size=10, color="334155")
    section_font = Font(name="Calibri", size=11, bold=True, color="0F172A")
    tbl_hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="1E293B")
    bold_font = Font(name="Calibri", size=10, bold=True, color="0F172A")
    green_font = Font(name="Calibri", size=10, bold=True, color="166534")
    amber_font = Font(name="Calibri", size=10, bold=True, color="92400E")
    red_font = Font(name="Calibri", size=10, bold=True, color="991B1B")
    gray_font = Font(name="Calibri", size=10, bold=True, color="475569")

    thin_side = Side(style="thin", color="CBD5E1")
    med_top = Side(style="medium", color="475569")
    grid_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    total_border = Border(left=thin_side, right=thin_side, top=med_top, bottom=med_top)

    def init_sheet(ws, subtitle_text: str, col_count: int):
        last_col = get_column_letter(col_count)
        ws.merge_cells(f"A1:{last_col}1")
        ws["A1"] = college_name
        ws["A1"].fill = banner_fill
        ws["A1"].font = title_font
        ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[1].height = 28

        ws.merge_cells(f"A2:{last_col}2")
        ws["A2"] = f"{subtitle_text}   |   {data['period'].title()}: {data['period_label']} ({data['start_date']} to {data['end_date']})   |   Department: {data['department']}   |   Generated: {generated}"
        ws["A2"].fill = meta_fill
        ws["A2"].font = meta_font
        ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
        ws.row_dimensions[2].height = 22
        ws.row_dimensions[3].height = 10

        ws.views.sheetView[0].showGridLines = True
        ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

    def write_table_header(ws, row_idx: int, headers: list[str], left_cols: tuple[int, ...] = (1,)):
        ws.row_dimensions[row_idx].height = 24
        for col, h in enumerate(headers, start=1):
            c = ws.cell(row=row_idx, column=col, value=h)
            c.fill = tbl_hdr_fill
            c.font = tbl_hdr_font
            c.alignment = Alignment(horizontal="left" if col in left_cols else "center", vertical="center")
            c.border = grid_border

    # ------------------------------------------------------------------
    # Sheet 1: Summary & Trends
    # ------------------------------------------------------------------
    ws1 = wb.active
    ws1.title = "Summary & Trends"
    init_sheet(ws1, "Attendance Analytics Summary", 8)

    ws1.cell(row=4, column=1, value="Executive Summary").font = section_font
    ws1.row_dimensions[4].height = 22
    write_table_header(ws1, 5, ["Metric", "Value", "Details"], left_cols=(1, 3))
    ws1.merge_cells("C5:H5")
    for col in range(3, 9):
        ws1.cell(row=5, column=col).border = grid_border
        ws1.cell(row=5, column=col).fill = tbl_hdr_fill

    summary_rows = [
        ("Overall Attendance Rate", round(s["attendance_rate"] / 100.0, 4), f"{s['present']} present out of {s['total_records']} total marked records", True),
        ("Working Days Recorded", s["working_days"], f"Non-Sunday dates with attendance between {data['start_date']} and {data['end_date']}", False),
        ("Active Students", s["total_students"], f"Department scope: {data['department']}", False),
        ("On-Time Arrivals", s["on_time"], f"{s['on_time_rate']}% of present arrivals", False),
        ("Late Arrivals", s["late"], f"{s['late_rate']}% of present arrivals", False),
        ("Absent Marks", s["absent"], f"{s['low_attendance_count']} student(s) below {data['threshold']}%", False),
    ]
    for idx, (m_name, m_val, m_detail, is_pct) in enumerate(summary_rows):
        r = 6 + idx
        ws1.row_dimensions[r].height = 21
        fill = zebra_fill if idx % 2 == 1 else white_fill
        c1 = ws1.cell(row=r, column=1, value=m_name)
        c1.font = bold_font
        c1.fill = fill
        c1.border = grid_border
        c1.alignment = Alignment(horizontal="left", vertical="center")

        c2 = ws1.cell(row=r, column=2, value=m_val)
        c2.font = bold_font
        c2.fill = fill
        c2.border = grid_border
        c2.alignment = Alignment(horizontal="center", vertical="center")
        if is_pct:
            c2.number_format = "0.0%"

        ws1.merge_cells(f"C{r}:H{r}")
        c3 = ws1.cell(row=r, column=3, value=m_detail)
        c3.font = body_font
        c3.alignment = Alignment(horizontal="left", vertical="center")
        for col in range(3, 9):
            cell = ws1.cell(row=r, column=col)
            cell.fill = fill
            cell.border = grid_border

    trend_title_row = 13
    ws1.row_dimensions[12].height = 12
    ws1.cell(row=trend_title_row, column=1, value="Period Breakdown (Late vs On-Time)").font = section_font
    ws1.row_dimensions[trend_title_row].height = 22

    trend_hdr_row = 14
    trend_headers = ["Period", "Date", "On-Time", "Late", "Present", "Absent", "Total Marked", "Attendance %"]
    write_table_header(ws1, trend_hdr_row, trend_headers, left_cols=(1, 2))

    for idx, b in enumerate(data["trend"]):
        r = trend_hdr_row + 1 + idx
        ws1.row_dimensions[r].height = 20
        fill = gray_fill if b["is_sunday"] else (zebra_fill if idx % 2 == 1 else white_fill)
        vals = [
            b["full_label"],
            b["date"],
            b["on_time"],
            b["late"],
            b["present"],
            b["absent"],
            b["total"],
            round(b["attendance_rate"] / 100.0, 4) if b["total"] > 0 else ("Sunday" if b["is_sunday"] else 0.0),
        ]
        for col, val in enumerate(vals, start=1):
            c = ws1.cell(row=r, column=col, value=val)
            c.fill = fill
            c.font = body_font
            c.border = grid_border
            c.alignment = Alignment(horizontal="left" if col <= 2 else "center", vertical="center")
            if col == 8 and isinstance(val, float):
                c.number_format = "0.0%"

    total_row_1 = trend_hdr_row + 1 + len(data["trend"])
    ws1.row_dimensions[total_row_1].height = 22
    t1_vals = ["TOTAL", "-", s["on_time"], s["late"], s["present"], s["absent"], s["total_records"], round(s["attendance_rate"] / 100.0, 4)]
    for col, val in enumerate(t1_vals, start=1):
        c = ws1.cell(row=total_row_1, column=col, value=val)
        c.fill = total_fill
        c.font = bold_font
        c.border = total_border
        c.alignment = Alignment(horizontal="left" if col <= 2 else "center", vertical="center")
        if col == 8:
            c.number_format = "0.0%"

    _auto_fit_columns(ws1, min_width=14, max_width=32, extra_pad=6)

    # ------------------------------------------------------------------
    # Sheet 2: Department Summary
    # ------------------------------------------------------------------
    ws2 = wb.create_sheet("Department Summary")
    init_sheet(ws2, "Department-Wise Attendance Summary", 10)

    dept_headers = ["Department", "Students", "On-Time", "Late", "Present", "Absent", "Total Marked", "Attendance %", "Late %", "Status"]
    write_table_header(ws2, 4, dept_headers, left_cols=(1,))

    for idx, d in enumerate(data["departments_breakdown"]):
        r = 5 + idx
        ws2.row_dimensions[r].height = 21
        row_fill = zebra_fill if idx % 2 == 1 else white_fill
        if d["total"] == 0:
            status_txt, st_fill, st_font = "NO RECORDS", gray_fill, gray_font
        elif d["attendance_rate"] < data["threshold"]:
            status_txt, st_fill, st_font = "LOW (<75%)", red_fill, red_font
        elif d["attendance_rate"] < 85.0:
            status_txt, st_fill, st_font = "MODERATE", amber_fill, amber_font
        else:
            status_txt, st_fill, st_font = "GOOD", green_fill, green_font

        vals = [
            d["department"],
            d["student_count"],
            d["on_time"],
            d["late"],
            d["present"],
            d["absent"],
            d["total"],
            round(d["attendance_rate"] / 100.0, 4),
            round(d["late_rate"] / 100.0, 4),
            status_txt,
        ]
        for col, val in enumerate(vals, start=1):
            c = ws2.cell(row=r, column=col, value=val)
            c.fill = st_fill if col == 10 else row_fill
            c.font = st_font if col == 10 else (bold_font if col == 1 else body_font)
            c.border = grid_border
            c.alignment = Alignment(horizontal="left" if col == 1 else "center", vertical="center")
            if col in (8, 9):
                c.number_format = "0.0%"

    total_row_2 = 5 + len(data["departments_breakdown"])
    ws2.row_dimensions[total_row_2].height = 22
    t2_vals = ["TOTAL", s["total_students"], s["on_time"], s["late"], s["present"], s["absent"], s["total_records"], round(s["attendance_rate"] / 100.0, 4), round(s["late_rate"] / 100.0, 4), "-"]
    for col, val in enumerate(t2_vals, start=1):
        c = ws2.cell(row=total_row_2, column=col, value=val)
        c.fill = total_fill
        c.font = bold_font
        c.border = total_border
        c.alignment = Alignment(horizontal="left" if col == 1 else "center", vertical="center")
        if col in (8, 9):
            c.number_format = "0.0%"

    if data["departments_breakdown"]:
        ws2.auto_filter.ref = f"A4:J{4 + len(data['departments_breakdown'])}"
    _auto_fit_columns(ws2, min_width=13, max_width=32, extra_pad=6)

    # ------------------------------------------------------------------
    # Sheet 3: Low Attendance (<75%)
    # ------------------------------------------------------------------
    ws3 = wb.create_sheet("Low Attendance (<75%)")
    init_sheet(ws3, f"Students Below {data['threshold']}% Attendance", 10)

    low_headers = ["Student ID", "Name", "Department", "Year", "On-Time", "Late", "Absent", "Total Days", "Attendance %", "Status"]
    write_table_header(ws3, 4, low_headers, left_cols=(1, 2, 3))

    if data["low_attendance_students"]:
        for idx, st in enumerate(data["low_attendance_students"]):
            r = 5 + idx
            ws3.row_dimensions[r].height = 21
            row_fill = zebra_fill if idx % 2 == 1 else white_fill
            vals = [
                st["student_id"],
                st["name"],
                st["department"],
                st["year"],
                st["on_time"],
                st["late"],
                st["absent"],
                st["total"],
                round(st["attendance_rate"] / 100.0, 4),
                f"LOW (<{data['threshold']}%)",
            ]
            for col, val in enumerate(vals, start=1):
                c = ws3.cell(row=r, column=col, value=val)
                c.fill = red_fill if col in (9, 10) else row_fill
                c.font = red_font if col in (9, 10) else (bold_font if col == 2 else body_font)
                c.border = grid_border
                c.alignment = Alignment(horizontal="left" if col in (1, 2, 3) else "center", vertical="center")
                if col == 9:
                    c.number_format = "0.0%"
        ws3.auto_filter.ref = f"A4:J{4 + len(data['low_attendance_students'])}"
    else:
        ws3.merge_cells("A5:J5")
        c = ws3["A5"]
        c.value = f"All students with recorded attendance are at or above {data['threshold']}%."
        c.fill = green_fill
        c.font = green_font
        c.alignment = Alignment(horizontal="center", vertical="center")
        for col in range(1, 11):
            ws3.cell(row=5, column=col).border = grid_border
        ws3.row_dimensions[5].height = 24

    _auto_fit_columns(ws3, min_width=13, max_width=32, extra_pad=6)

    # ------------------------------------------------------------------
    # Sheet 4: All Students
    # ------------------------------------------------------------------
    ws4 = wb.create_sheet("All Students")
    init_sheet(ws4, "Complete Student Attendance Roster", 10)

    all_headers = ["Student ID", "Name", "Department", "Year", "On-Time", "Late", "Absent", "Total Days", "Attendance %", "Status"]
    write_table_header(ws4, 4, all_headers, left_cols=(1, 2, 3))

    for idx, st in enumerate(data["student_standings"]):
        r = 5 + idx
        ws4.row_dimensions[r].height = 21
        row_fill = zebra_fill if idx % 2 == 1 else white_fill
        if st["total"] == 0:
            flag, st_fill, st_font = "NO RECORDS", gray_fill, gray_font
        elif st["low_attendance"]:
            flag, st_fill, st_font = "LOW (<75%)", red_fill, red_font
        else:
            flag, st_fill, st_font = "OK", green_fill, green_font

        vals = [
            st["student_id"],
            st["name"],
            st["department"],
            st["year"],
            st["on_time"],
            st["late"],
            st["absent"],
            st["total"],
            round(st["attendance_rate"] / 100.0, 4),
            flag,
        ]
        for col, val in enumerate(vals, start=1):
            c = ws4.cell(row=r, column=col, value=val)
            c.fill = st_fill if col == 10 else row_fill
            c.font = st_font if col == 10 else (bold_font if col == 2 else body_font)
            c.border = grid_border
            c.alignment = Alignment(horizontal="left" if col in (1, 2, 3) else "center", vertical="center")
            if col == 9:
                c.number_format = "0.0%"

    total_row_4 = 5 + len(data["student_standings"])
    ws4.row_dimensions[total_row_4].height = 22
    t4_vals = ["TOTAL", f"{s['total_students']} Student(s)", "-", "-", s["on_time"], s["late"], s["absent"], s["total_records"], round(s["attendance_rate"] / 100.0, 4), f"{s['low_attendance_count']} Low"]
    for col, val in enumerate(t4_vals, start=1):
        c = ws4.cell(row=total_row_4, column=col, value=val)
        c.fill = total_fill
        c.font = bold_font
        c.border = total_border
        c.alignment = Alignment(horizontal="left" if col in (1, 2) else "center", vertical="center")
        if col == 9:
            c.number_format = "0.0%"

    if data["student_standings"]:
        ws4.auto_filter.ref = f"A4:J{4 + len(data['student_standings'])}"
    _auto_fit_columns(ws4, min_width=13, max_width=32, extra_pad=6)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_trend_svg(trend: list[dict]) -> str:
    """Render an offline crisp SVG stacked bar + attendance % chart for HTML/PDF reports."""
    if not trend or not any(b["total"] > 0 for b in trend):
        return '<div class="empty">No attendance records found for this period.</div>'

    n = len(trend)
    pad_l, pad_r, pad_t, pad_b = 40, 42, 24, 38
    plot_h = 180
    plot_w = max(680, n * (26 if n > 15 else 62))
    total_w = plot_w + pad_l + pad_r
    total_h = plot_h + pad_t + pad_b

    max_total = max(1, max(b["total"] for b in trend))
    slot_w = plot_w / n
    bar_w = max(10.0, min(36.0, slot_w * 0.56))

    parts = [f'<svg viewBox="0 0 {total_w} {total_h}" style="width:100%;height:auto;display:block;">']
    for pct in (0, 25, 50, 75, 100):
        y = pad_t + plot_h - (pct / 100.0) * plot_h
        dash = ' stroke-dasharray="4,4"' if pct == 75 else ""
        stroke = "#ef4444" if pct == 75 else "#e2e8f0"
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + plot_w}" y2="{y:.1f}" stroke="{stroke}" stroke-width="1"{dash}/>')
        parts.append(f'<text x="{pad_l + plot_w + 6}" y="{y + 4:.1f}" fill="#64748b" font-size="10">{pct}%</text>')

    parts.append(f'<text x="{pad_l - 6}" y="{pad_t + 8}" text-anchor="end" fill="#64748b" font-size="10">{max_total}</text>')
    parts.append(f'<text x="{pad_l - 6}" y="{pad_t + plot_h + 3}" text-anchor="end" fill="#64748b" font-size="10">0</text>')

    line_pts = []
    for idx, b in enumerate(trend):
        cx = pad_l + idx * slot_w + slot_w / 2.0
        bx = cx - bar_w / 2.0
        cur_y = pad_t + plot_h
        for count, color in ((b["on_time"], "#10b981"), (b["late"], "#f59e0b"), (b["absent"], "#ef4444")):
            if count > 0:
                h = (count / max_total) * plot_h
                cur_y -= h
                parts.append(f'<rect x="{bx:.1f}" y="{cur_y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="2" fill="{color}"/>')

        if b["total"] > 0:
            py = pad_t + plot_h - (b["attendance_rate"] / 100.0) * plot_h
            line_pts.append((cx, py, b["attendance_rate"]))

        lbl_color = "#94a3b8" if b["is_sunday"] else "#334155"
        parts.append(f'<text x="{cx:.1f}" y="{pad_t + plot_h + 18}" text-anchor="middle" fill="{lbl_color}" font-size="10.5">{html_lib.escape(b["label"])}</text>')

    if len(line_pts) > 1:
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in line_pts)
        parts.append(f'<polyline fill="none" stroke="#0f172a" stroke-width="2.2" points="{pts_str}"/>')

    for x, y, rate in line_pts:
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.8" fill="#C50337" stroke="#ffffff" stroke-width="1.5"><title>{rate}%</title></circle>')

    parts.append("</svg>")
    return "".join(parts)


def build_analytics_html(data: dict, college_name: str = DEFAULT_COLLEGE_NAME, fragment: bool = False) -> str:
    """Build a print/PDF-ready visual HOD executive report in HTML (full doc or embeddable fragment)."""
    s = data["summary"]
    generated = datetime.now().strftime("%d %b %Y, %I:%M %p")
    trend_svg = _build_trend_svg(data["trend"])

    dept_cards = []
    for d in data["departments_breakdown"]:
        rate = d["attendance_rate"] if d["total"] > 0 else 0
        bar_color = "#ef4444" if (d["total"] > 0 and rate < data["threshold"]) else ("#f59e0b" if (d["total"] > 0 and rate < 85) else "#10b981")
        rate_label = f"{rate}%" if d["total"] > 0 else "No records"
        dept_cards.append(f"""
            <div class="dept-item">
                <div class="dept-top">
                    <span><strong>{html_lib.escape(d['department'])}</strong> <small>({d['student_count']} students)</small></span>
                    <strong>{rate_label}</strong>
                </div>
                <div class="bar-track"><div class="bar-fill" style="width:{rate}%;background:{bar_color};"></div></div>
                <div class="dept-meta">On-Time: <b>{d['on_time']}</b> &bull; Late: <b>{d['late']}</b> ({d['late_rate']}%) &bull; Absent: <b>{d['absent']}</b></div>
            </div>
        """)
    dept_html = "".join(dept_cards) or '<div class="empty">No departments recorded.</div>'

    if data["low_attendance_students"]:
        low_rows = "".join(
            f"<tr><td>{html_lib.escape(st['student_id'])}</td><td><strong>{html_lib.escape(st['name'])}</strong></td>"
            f"<td>{html_lib.escape(st['department'])} (Yr {html_lib.escape(st['year'])})</td>"
            f"<td>{st['on_time']} / {st['late']} / {st['absent']}</td>"
            f"<td><span class='badge low'>{st['attendance_rate']}%</span></td></tr>"
            for st in data["low_attendance_students"]
        )
    else:
        low_rows = f"<tr><td colspan='5' style='text-align:center;color:#15803d;font-weight:600;'>All students with attendance records are at or above {data['threshold']}%.</td></tr>"

    student_rows = "".join(
        (
            f"<tr><td>{html_lib.escape(st['student_id'])}</td><td><strong>{html_lib.escape(st['name'])}</strong></td>"
            f"<td>{html_lib.escape(st['department'])}</td><td>{html_lib.escape(st['year'])}</td>"
            f"<td>{st['on_time']}</td><td>{st['late']}</td><td>{st['absent']}</td><td>{st['total']}</td>"
            f"<td><span class='badge {'neutral' if st['total'] == 0 else ('low' if st['low_attendance'] else 'ok')}'>"
            f"{'No records' if st['total'] == 0 else str(st['attendance_rate']) + '%'}</span></td></tr>"
        )
        for st in data["student_standings"]
    )

    scoped_css = """
  .hod-report-sheet { max-width: 1080px; margin: 0 auto; background: #fff; color: #0f172a; font-family: "Segoe UI", Arial, sans-serif; border-radius: 14px; box-shadow: 0 12px 35px rgba(15,23,42,0.08); overflow: hidden; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .hod-report-sheet * { box-sizing: border-box; }
  .hod-report-sheet .banner { background: linear-gradient(135deg, #9f1239, #be123c); color: #fff; padding: 22px 28px; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
  .hod-report-sheet .banner h1 { margin: 0; font-size: 20px; color: #fff; }
  .hod-report-sheet .banner p { margin: 5px 0 0; font-size: 13px; color: rgba(255,255,255,0.92); }
  .hod-report-sheet .print-btn { background: #fff; color: #9f1239; border: none; padding: 10px 16px; border-radius: 8px; font-weight: 700; cursor: pointer; font-size: 13px; }
  .hod-report-sheet .content { padding: 24px 28px; display: flex; flex-direction: column; gap: 20px; }
  .hod-report-sheet .kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
  .hod-report-sheet .kpi { border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px; background: #f8fafc; }
  .hod-report-sheet .kpi small { display: block; text-transform: uppercase; font-size: 11px; color: #64748b; font-weight: 700; letter-spacing: 0.04em; }
  .hod-report-sheet .kpi strong { display: block; font-size: 24px; margin: 4px 0; color: #0f172a; }
  .hod-report-sheet .kpi span { font-size: 12px; color: #475569; }
  .hod-report-sheet .card { border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px 18px; background: #fff; }
  .hod-report-sheet .card-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }
  .hod-report-sheet .card h2 { margin: 0; font-size: 15px; color: #0f172a; }
  .hod-report-sheet .legend { display: flex; gap: 14px; font-size: 12px; color: #475569; }
  .hod-report-sheet .dot { width: 10px; height: 10px; border-radius: 3px; display: inline-block; margin-right: 5px; }
  .hod-report-sheet .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .hod-report-sheet .dept-item { border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; margin-bottom: 8px; }
  .hod-report-sheet .dept-top { display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 6px; color: #0f172a; }
  .hod-report-sheet .bar-track { height: 8px; background: #e2e8f0; border-radius: 99px; overflow: hidden; margin-bottom: 5px; }
  .hod-report-sheet .bar-fill { height: 100%; border-radius: 99px; }
  .hod-report-sheet .dept-meta { font-size: 11.5px; color: #475569; }
  .hod-report-sheet table { width: 100%; border-collapse: collapse; font-size: 12.5px; color: #0f172a; }
  .hod-report-sheet th { background: #0f172a; color: #fff; text-align: left; padding: 8px 10px; font-size: 11px; text-transform: uppercase; }
  .hod-report-sheet td { padding: 8px 10px; border-bottom: 1px solid #e2e8f0; color: #0f172a; }
  .hod-report-sheet tr:nth-child(even) td { background: #f8fafc; }
  .hod-report-sheet .badge { padding: 2px 8px; border-radius: 99px; font-size: 11px; font-weight: 700; display: inline-block; }
  .hod-report-sheet .badge.ok { background: #dcfce7; color: #166534; }
  .hod-report-sheet .badge.low { background: #fee2e2; color: #991b1b; }
  .hod-report-sheet .badge.neutral { background: #e2e8f0; color: #475569; }
  .hod-report-sheet .empty { text-align: center; color: #64748b; padding: 18px; font-size: 13px; }
"""

    inner_btn = "" if fragment else '<button class="print-btn no-print" onclick="window.print()">Print / Save PDF</button>'
    sheet_html = f"""<div class="hod-report-sheet">
  <div class="banner">
    <div>
      <h1>{html_lib.escape(college_name)}</h1>
      <p>Attendance Analytics Report &bull; {html_lib.escape(data['period'].title())}: <strong>{html_lib.escape(data['period_label'])}</strong> ({data['start_date']} to {data['end_date']}) &bull; Department: <strong>{html_lib.escape(data['department'])}</strong> &bull; Generated: {generated}</p>
    </div>
    {inner_btn}
  </div>
  <div class="content">
    <div class="kpis">
      <div class="kpi"><small>Overall Attendance</small><strong>{s['attendance_rate']}%</strong><span>{s['present']} present / {s['total_records']} marks ({s['working_days']} days)</span></div>
      <div class="kpi"><small>On-Time Arrivals</small><strong style="color:#059669;">{s['on_time']}</strong><span>{s['on_time_rate']}% of present arrivals</span></div>
      <div class="kpi"><small>Late Arrivals</small><strong style="color:#d97706;">{s['late']}</strong><span>{s['late_rate']}% of present arrivals</span></div>
      <div class="kpi"><small>Low Attendance (&lt; {data['threshold']}%)</small><strong style="color:#dc2626;">{s['low_attendance_count']}</strong><span>{s['absent']} total absent marks</span></div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2>Late vs On-Time Trend &amp; Attendance %</h2>
        <div class="legend">
          <span><i class="dot" style="background:#10b981;"></i>On-Time</span>
          <span><i class="dot" style="background:#f59e0b;"></i>Late</span>
          <span><i class="dot" style="background:#ef4444;"></i>Absent</span>
          <span><i class="dot" style="background:#C50337;border-radius:99px;"></i>Attendance %</span>
        </div>
      </div>
      {trend_svg}
    </div>

    <div class="grid-2">
      <div class="card">
        <div class="card-head"><h2>Department-Wise Performance</h2></div>
        {dept_html}
      </div>
      <div class="card">
        <div class="card-head"><h2>Low Attendance Alert (&lt; {data['threshold']}%)</h2></div>
        <table>
          <thead><tr><th>ID</th><th>Name</th><th>Dept / Year</th><th>On-Time / Late / Abs</th><th>Rate</th></tr></thead>
          <tbody>{low_rows}</tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-head"><h2>All Students Performance Summary</h2></div>
      <table>
        <thead><tr><th>Student ID</th><th>Name</th><th>Department</th><th>Year</th><th>On-Time</th><th>Late</th><th>Absent</th><th>Days</th><th>Rate</th></tr></thead>
        <tbody>{student_rows}</tbody>
      </table>
    </div>
  </div>
</div>"""

    if fragment:
        return f"<style>{scoped_css}</style>{sheet_html}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Attendance Analytics Report - {html_lib.escape(data['period_label'])}</title>
<style>
  body {{ margin: 0; padding: 24px; font-family: "Segoe UI", Arial, sans-serif; background: #f1f5f9; color: #0f172a; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
{scoped_css}
  @media print {{
    body {{ background: #fff; padding: 0; }}
    .hod-report-sheet {{ box-shadow: none; border-radius: 0; }}
    .no-print {{ display: none !important; }}
    .hod-report-sheet .card {{ break-inside: avoid; }}
  }}
</style>
</head>
<body>
{sheet_html}
</body>
</html>"""
