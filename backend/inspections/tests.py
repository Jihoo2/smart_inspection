"""STEP 07 설계 검증 — 태형님 STEP 05 '샘플 데이터로 연결 확인' 을 그대로 재현한다.

J001: 플라스틱 2개 → SUCCESS · NG · 검출 2건
J002: 판정 불가   → SUCCESS · UNKNOWN · 검출 0건
J003: 서버 오류   → FAILED · 결과 없음
기대: 전체 2, OK 0, NG 1, UNKNOWN 1, 유형별 plastic 2개, 작업 실패율 33.33%
"""
from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.test import TestCase
from django.utils import timezone

from dashboard.kpi import fail_rate

from .models import DetectionResult, Device, InferenceEvent, InspectionJob


class SampleDataTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.worker = User.objects.create_user("worker", password="pw")
        cls.device = Device.objects.create(device_name="모의 컨베이어", device_type="mock_conveyor")
        now = timezone.now()

        j1 = InspectionJob.objects.create(user=cls.worker, image_ref="a.jpg", status="SUCCESS", finished_at=now)
        e1 = InferenceEvent.objects.create(job=j1, device=cls.device, decision="NG", rule_version="rules-v0.1")
        DetectionResult.objects.create(event=e1, defect_type="plastic", x_min=10, y_min=10, x_max=40, y_max=30, confidence=0.9)
        DetectionResult.objects.create(event=e1, defect_type="plastic", x_min=50, y_min=60, x_max=80, y_max=90, confidence=0.8)

        j2 = InspectionJob.objects.create(user=cls.worker, image_ref="b.jpg", status="SUCCESS", finished_at=now)
        InferenceEvent.objects.create(job=j2, device=cls.device, decision="UNKNOWN", rule_version="rules-v0.1",
                                      reasons=["blur 42.1 < 100"])

        cls.j3 = InspectionJob.objects.create(user=cls.worker, image_ref="c.jpg", status="FAILED", finished_at=now,
                                              failure_reason="AI 서버에 연결할 수 없습니다")

    def test_today_counts(self):
        c = InferenceEvent.objects.aggregate(
            ok=Count("pk", filter=Q(decision="OK")), ng=Count("pk", filter=Q(decision="NG")),
            unknown=Count("pk", filter=Q(decision="UNKNOWN")))
        self.assertEqual((c["ok"], c["ng"], c["unknown"]), (0, 1, 1))
        self.assertEqual(sum(c.values()), 2)                     # 요청 3건인데 결과 2건 (FAILED 제외)

    def test_defect_type_counts(self):
        rows = list(DetectionResult.objects.values("defect_type").annotate(n=Count("pk")))
        self.assertEqual(rows, [{"defect_type": "plastic", "n": 2}])

    def test_fail_rate(self):
        j = InspectionJob.objects.filter(finished_at__isnull=False).aggregate(
            s=Count("pk", filter=Q(status="SUCCESS")), f=Count("pk", filter=Q(status="FAILED")))
        self.assertEqual(fail_rate(j["s"], j["f"]), 33.33)

    def test_failed_job_has_no_event(self):
        self.assertFalse(InferenceEvent.objects.filter(job=self.j3).exists())

    # ── DB 제약조건 (STEP 06 데이터 검증 기준) ──
    def _assert_rejected(self, fn):
        with self.assertRaises(IntegrityError), transaction.atomic():
            fn()

    def test_one_event_per_job(self):
        job = InspectionJob.objects.get(image_ref="a.jpg")
        self._assert_rejected(lambda: InferenceEvent.objects.create(job=job, decision="OK", rule_version="v"))

    def test_invalid_values_rejected(self):
        job = InspectionJob.objects.create(user=self.worker, image_ref="d.jpg")
        self._assert_rejected(lambda: InferenceEvent.objects.create(job=job, decision="BAD", rule_version="v"))
        self._assert_rejected(lambda: InspectionJob.objects.create(user=self.worker, image_ref="e.jpg", status="DONE"))
        self._assert_rejected(lambda: Device.objects.create(device_name="x", device_type="y", run_state="ON"))

    def test_bbox_and_confidence_rejected(self):
        event = InferenceEvent.objects.get(decision="NG")
        self._assert_rejected(lambda: DetectionResult.objects.create(
            event=event, defect_type="plastic", x_min=40, y_min=10, x_max=10, y_max=30))     # x_min > x_max
        self._assert_rejected(lambda: DetectionResult.objects.create(
            event=event, defect_type="plastic", x_min=1, y_min=1, x_max=2, y_max=2, confidence=1.5))

    def test_review_keeps_original_decision(self):
        event = InferenceEvent.objects.get(decision="UNKNOWN")
        admin = User.objects.create_user("admin", password="pw", is_staff=True)
        event.review_decision, event.review_note, event.reviewer, event.reviewed_at = "OK", "육안 확인", admin, timezone.now()
        event.save()
        event.refresh_from_db()
        self.assertEqual(event.decision, "UNKNOWN")       # 최초 AI 판정 유지 (KPI 기준)
        self.assertTrue(event.is_reviewed)
