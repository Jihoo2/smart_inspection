from datetime import timedelta

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from inspections.models import DetectionResult, InferenceEvent, InspectionJob

from .kpi import defect_rate, fail_rate, unknown_rate


class KpiTests(SimpleTestCase):
    """docs/05_KPI정의서 예시값과 같은지 확인"""

    def test_defect_rate_example(self):
        self.assertEqual(defect_rate(ok=112, ng=6), 5.08)

    def test_unknown_rate_example(self):
        self.assertEqual(unknown_rate(ok=112, ng=6, unknown=2), 1.67)

    def test_fail_rate_example(self):
        # 요청 10건: 성공 7, 실패 1, 진행 중 2 → 12.5%
        self.assertEqual(fail_rate(success=7, failed=1), 12.5)

    def test_zero_denominator_is_na(self):
        # 오늘 결과가 전부 UNKNOWN → 불량 판정률 N/A
        self.assertIsNone(defect_rate(ok=0, ng=0))


class StatsTodayTests(TestCase):
    """GET /api/v1/stats/today/ — 오늘 건수만 세고, 실패는 판정 건수와 따로 센다"""

    def setUp(self):
        self.user = User.objects.create_user("worker1", password="pw")
        self.client.force_login(self.user)

    def add(self, decision=None, days_ago=0):
        when = timezone.now() - timedelta(days=days_ago)
        status = "FAILED" if decision is None else "SUCCESS"
        job = InspectionJob.objects.create(user=self.user, image_ref="a.jpg", status=status, finished_at=when)
        if decision:
            ev = InferenceEvent.objects.create(job=job, decision=decision, rule_version="rules-v0.2")
            InferenceEvent.objects.filter(pk=ev.pk).update(recorded_at=when)   # auto_now_add 덮어쓰기

    def test_empty_day_is_zero_and_na(self):
        body = self.client.get("/api/v1/stats/today/").json()
        self.assertEqual((body["total"], body["failed"]), (0, 0))
        self.assertIsNone(body["defect_rate"])

    def test_counts_today_only(self):
        for d in ["OK", "OK", "NG", "UNKNOWN"]:
            self.add(d)
        self.add(None)              # 오늘 실패 1건
        self.add("NG", days_ago=1)  # 어제 → 제외
        body = self.client.get("/api/v1/stats/today/").json()
        self.assertEqual((body["total"], body["ok"], body["ng"], body["unknown"], body["failed"]), (4, 2, 1, 1, 1))
        self.assertEqual(body["defect_rate"], 33.33)
        self.assertEqual(body["unknown_rate"], 25.0)
        self.assertEqual(body["fail_rate"], 20.0)

    def test_login_required(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/v1/stats/today/").status_code, 403)


class StatsAdminTests(TestCase):
    """7일 집계 · 이물 유형별 집계"""

    def setUp(self):
        self.user = User.objects.create_user("admin1", password="pw", is_staff=True)
        self.client.force_login(self.user)

    def add(self, decision, days_ago=0, boxes=()):
        when = timezone.now() - timedelta(days=days_ago)
        job = InspectionJob.objects.create(user=self.user, image_ref="a.jpg", status="SUCCESS", finished_at=when)
        ev = InferenceEvent.objects.create(job=job, decision=decision, rule_version="rules-v0.2")
        InferenceEvent.objects.filter(pk=ev.pk).update(recorded_at=when)
        for name in boxes:
            DetectionResult.objects.create(event=ev, defect_type=name, x_min=1, y_min=1, x_max=2, y_max=2,
                                           confidence=0.9)

    def test_daily_fills_empty_days(self):
        self.add("OK")
        self.add("NG")
        self.add("NG", days_ago=2)
        body = self.client.get("/api/v1/stats/daily/?days=7").json()
        self.assertEqual(len(body), 7)                       # 검사 없는 날도 0 으로 채움
        self.assertEqual((body[-1]["ok"], body[-1]["ng"]), (1, 1))   # 마지막 = 오늘
        self.assertEqual(body[-3]["ng"], 1)                  # 2일 전
        self.assertEqual(body[0]["ok"] + body[0]["ng"] + body[0]["unknown"], 0)

    def test_daily_bad_days_is_400(self):
        self.assertEqual(self.client.get("/api/v1/stats/daily/?days=abc").status_code, 400)

    def test_defect_types_counts_ng_only(self):
        self.add("NG", boxes=["plastic_stone_metal", "plastic_stone_metal", "branch"])
        self.add("NG", boxes=["plastic_stone_metal"])
        self.add("UNKNOWN", boxes=["leaf_paper"])            # UNKNOWN 후보는 세지 않음
        self.add("NG", days_ago=1, boxes=["insect"])         # 어제 → 제외
        body = self.client.get("/api/v1/stats/defect-types/").json()
        self.assertEqual(body[0], {"defect_type": "plastic_stone_metal", "label": "플라스틱·돌·금속",
                                   "count": 3, "images": 2})
        self.assertEqual([r["defect_type"] for r in body], ["plastic_stone_metal", "branch"])

    def test_defect_types_bad_date_is_400(self):
        self.assertEqual(self.client.get("/api/v1/stats/defect-types/?date=12-08").status_code, 400)


class SystemHealthTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user("admin1", password="pw", is_staff=True)

    def test_worker_forbidden(self):
        self.client.force_login(User.objects.create_user("worker1", password="pw"))
        self.assertEqual(self.client.get("/api/v1/system/health/").status_code, 403)

    def test_reports_each_part(self):
        from unittest.mock import MagicMock, patch
        self.client.force_login(self.admin)
        fake = MagicMock()
        fake.json.return_value = {"status": "ok", "model_loaded": True, "model_name": "kimchi-yolo", "version": "v1"}
        with patch("dashboard.views.httpx.get", return_value=fake), \
             patch("config.celery.app.control.inspect") as insp:
            insp.return_value.ping.return_value = {"celery@a": {"ok": "pong"}}
            body = self.client.get("/api/v1/system/health/").json()
        self.assertTrue(body["fastapi"]["ok"])
        self.assertTrue(body["postgres"]["ok"])
        self.assertTrue(body["celery"]["ok"])
        self.assertIn("run_state", body["conveyor"])


class MartBuildTests(TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = Path(tempfile.mkdtemp())
        self.admin = User.objects.create_user("admin1", password="pw", is_staff=True)
        self.client.force_login(self.admin)

    def add(self, decision, boxes=(), review=None):
        job = InspectionJob.objects.create(user=self.admin, image_ref="a.jpg", status="SUCCESS",
                                           finished_at=timezone.now())
        ev = InferenceEvent.objects.create(job=job, decision=decision, rule_version="rules-v0.2",
                                           review_decision=review)
        for name in boxes:
            DetectionResult.objects.create(event=ev, defect_type=name, x_min=1, y_min=1, x_max=2, y_max=2)

    def build(self, start, end):
        from django.test import override_settings
        with override_settings(LAKEHOUSE_DIR=self.tmp):
            return self.client.post("/api/v1/marts/build/", {"period_start": start, "period_end": end},
                                    content_type="application/json")

    def test_build_writes_files_and_snapshot(self):
        from pathlib import Path
        self.add("OK")
        self.add("NG", boxes=["branch", "branch"])
        self.add("UNKNOWN", review="OK")
        today = timezone.localdate().isoformat()
        r = self.build(today, today)
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body["source_count"], 3)
        self.assertEqual((body["summary"]["ok"], body["summary"]["ng"], body["summary"]["reviewed"]), (1, 1, 1))
        self.assertEqual(body["summary"]["defect_types"], {"branch": 2})
        out = Path(body["output_dir"])
        for f in ["raw/events.csv", "raw/detections.csv", "staging/events.csv", "mart/daily.csv",
                  "mart/defect_types.csv"]:
            self.assertTrue((out / f).exists(), f)

    def test_empty_period_still_works(self):
        r = self.build("2020-01-01", "2020-01-02")
        self.assertEqual((r.status_code, r.json()["source_count"]), (201, 0))

    def test_reversed_period_is_400(self):
        self.assertEqual(self.build("2026-12-08", "2026-12-01").status_code, 400)

    def test_worker_forbidden(self):
        self.client.force_login(User.objects.create_user("worker1", password="pw"))
        self.assertEqual(self.build("2026-12-01", "2026-12-08").status_code, 403)
