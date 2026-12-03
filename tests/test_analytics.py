"""Tests for Analytics Service and /api/analytics endpoints."""

from datetime import datetime
import io
import unittest
from unittest.mock import patch

import openpyxl

import app as app_module
from app import app
from analytics_service import get_analytics_data
from database.models import Attendance, Student, get_session, init_db
from middleware.cache import invalidate_cache


class TestAnalyticsFeature(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()

    def setUp(self):
        invalidate_cache()
        self.session = get_session()
        self.test_ids = ["TEST_AN_1", "TEST_AN_2", "TEST_AN_3"]
        for sid in self.test_ids:
            self.session.query(Attendance).filter(Attendance.student_id == sid).delete()
            self.session.query(Student).filter(Student.student_id == sid).delete()
        self.session.commit()

        self.s1 = Student(student_id="TEST_AN_1", name="Alice Analytics", department="TEST_AI", year="III")
        self.s2 = Student(student_id="TEST_AN_2", name="Bob Analytics", department="TEST_AI", year="III")
        self.s3 = Student(student_id="TEST_AN_3", name="Cara Analytics", department="TEST_CS", year="II")
        self.session.add_all([self.s1, self.s2, self.s3])
        self.session.commit()

        # Populate week of 2025-01-06 (Mon) .. 2025-01-12 (Sun)
        # TEST_AN_1: 4 on_time, 0 absent -> 100%
        # TEST_AN_2: 1 on_time, 1 late, 2 absent -> 50% (<75%)
        # TEST_AN_3: 2 on_time, 1 late, 1 absent -> 75% (not <75%)
        rows = [
            Attendance(student_id="TEST_AN_1", name="Alice Analytics", date=datetime(2025, 1, 6, 8, 10), status="on_time"),
            Attendance(student_id="TEST_AN_1", name="Alice Analytics", date=datetime(2025, 1, 7, 8, 15), status="on_time"),
            Attendance(student_id="TEST_AN_1", name="Alice Analytics", date=datetime(2025, 1, 8, 8, 20), status="present"),
            Attendance(student_id="TEST_AN_1", name="Alice Analytics", date=datetime(2025, 1, 9, 8, 12), status="on_time"),

            Attendance(student_id="TEST_AN_2", name="Bob Analytics", date=datetime(2025, 1, 6, 8, 25), status="on_time"),
            Attendance(student_id="TEST_AN_2", name="Bob Analytics", date=datetime(2025, 1, 7, 8, 45), status="late"),
            Attendance(student_id="TEST_AN_2", name="Bob Analytics", date=datetime(2025, 1, 8, 9, 31), status="absent"),
            Attendance(student_id="TEST_AN_2", name="Bob Analytics", date=datetime(2025, 1, 9, 9, 31), status="absent"),

            Attendance(student_id="TEST_AN_3", name="Cara Analytics", date=datetime(2025, 1, 6, 8, 20), status="on_time"),
            Attendance(student_id="TEST_AN_3", name="Cara Analytics", date=datetime(2025, 1, 7, 8, 40), status="late"),
            Attendance(student_id="TEST_AN_3", name="Cara Analytics", date=datetime(2025, 1, 8, 8, 18), status="on_time"),
            Attendance(student_id="TEST_AN_3", name="Cara Analytics", date=datetime(2025, 1, 9, 9, 31), status="absent"),

            # Sunday record should always be ignored
            Attendance(student_id="TEST_AN_2", name="Bob Analytics", date=datetime(2025, 1, 12, 10, 0), status="no_attendance"),

            # February 2025 record to verify month vs year bucketing
            Attendance(student_id="TEST_AN_1", name="Alice Analytics", date=datetime(2025, 2, 3, 8, 10), status="on_time"),
            Attendance(student_id="TEST_AN_2", name="Bob Analytics", date=datetime(2025, 2, 3, 8, 42), status="late"),
        ]
        self.session.add_all(rows)
        self.session.commit()

    def tearDown(self):
        for sid in self.test_ids:
            self.session.query(Attendance).filter(Attendance.student_id == sid).delete()
            self.session.query(Student).filter(Student.student_id == sid).delete()
        self.session.commit()
        self.session.close()
        invalidate_cache()

    def test_weekly_analytics_and_low_attendance(self):
        data = get_analytics_data(period="week", date_str="2025-01-08", department="TEST_AI")
        summary = data["summary"]
        self.assertEqual(data["start_date"], "2025-01-06")
        self.assertEqual(data["end_date"], "2025-01-12")
        self.assertEqual(summary["working_days"], 4)
        self.assertEqual(summary["on_time"], 5)
        self.assertEqual(summary["late"], 1)
        self.assertEqual(summary["absent"], 2)
        self.assertEqual(summary["attendance_rate"], 75.0)
        self.assertEqual(len(data["trend"]), 7)

        low_ids = [st["student_id"] for st in data["low_attendance_students"]]
        self.assertEqual(low_ids, ["TEST_AN_2"])

    def test_monthly_and_yearly_trends_and_departments(self):
        # Department filter excluded TEST_CS; with department="all", filter to test depts in assertions
        month_data = get_analytics_data(period="month", date_str="2025-01-15")
        self.assertEqual(month_data["start_date"], "2025-01-01")
        self.assertEqual(month_data["end_date"], "2025-01-31")
        self.assertEqual(len(month_data["trend"]), 31)

        depts = {d["department"]: d for d in month_data["departments_breakdown"]}
        self.assertIn("TEST_AI", depts)
        self.assertIn("TEST_CS", depts)
        self.assertEqual(depts["TEST_AI"]["attendance_rate"], 75.0)
        self.assertEqual(depts["TEST_CS"]["attendance_rate"], 75.0)

        year_data = get_analytics_data(period="year", date_str="2025-06-01", department="TEST_AI")
        self.assertEqual(year_data["start_date"], "2025-01-01")
        self.assertEqual(year_data["end_date"], "2025-12-31")
        self.assertEqual(len(year_data["trend"]), 12)
        jan_bucket = year_data["trend"][0]
        feb_bucket = year_data["trend"][1]
        self.assertEqual(jan_bucket["on_time"], 5)
        self.assertEqual(jan_bucket["late"], 1)
        self.assertEqual(jan_bucket["absent"], 2)
        self.assertEqual(feb_bucket["on_time"], 1)
        self.assertEqual(feb_bucket["late"], 1)

    def test_analytics_api_and_export_endpoints(self):
        with app.test_client() as client:
            res = client.get("/api/analytics?period=week&date=2025-01-08&department=TEST_AI")
            self.assertEqual(res.status_code, 200)
            payload = res.get_json()
            self.assertEqual(payload["summary"]["attendance_rate"], 75.0)
            self.assertEqual(payload["low_attendance_students"][0]["student_id"], "TEST_AN_2")

            exp_xlsx = client.get("/api/analytics/export?period=week&date=2025-01-08&department=TEST_AI")
            self.assertEqual(exp_xlsx.status_code, 200)
            self.assertIn("spreadsheetml", exp_xlsx.content_type)
            wb = openpyxl.load_workbook(io.BytesIO(exp_xlsx.data))
            self.assertEqual(
                wb.sheetnames,
                ["Summary & Trends", "Department Summary", "Low Attendance (<75%)", "All Students"],
            )
            self.assertIsNone(wb["Summary & Trends"].freeze_panes)
            self.assertEqual(wb["Summary & Trends"]["A5"].value, "Metric")
            self.assertEqual(wb["Low Attendance (<75%)"]["A5"].value, "TEST_AN_2")
            self.assertEqual(wb["All Students"]["A7"].value, "TOTAL")

            exp_html = client.get("/api/analytics/export?period=week&date=2025-01-08&department=TEST_AI&format=html")
            self.assertEqual(exp_html.status_code, 200)
            self.assertIn("text/html", exp_html.content_type)
            html_report = exp_html.get_data(as_text=True)
            self.assertIn("<svg", html_report)
            self.assertIn("Print / Save PDF", html_report)
            self.assertIn("Bob Analytics", html_report)

            exp_frag = client.get("/api/analytics/export?period=week&date=2025-01-08&department=TEST_AI&format=html&fragment=1")
            self.assertEqual(exp_frag.status_code, 200)
            frag_body = exp_frag.get_data(as_text=True)
            self.assertIn("hod-report-sheet", frag_body)
            self.assertNotIn("<!DOCTYPE html>", frag_body)

            with patch.object(app_module, "ensure_camera_thread"), \
                 patch("notification_service.start_absentee_scheduler"):
                dash = client.get("/")
                self.assertEqual(dash.status_code, 200)
                html = dash.get_data(as_text=True)
                self.assertIn("openAnalyticsModal()", html)
                self.assertIn("analytics-modal", html)


if __name__ == "__main__":
    unittest.main()
