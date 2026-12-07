"""[단계] 저장 구조 — 운영 DB 테이블 정의
기준: 태형님 STEP 06 물리 설계 (테이블 명세 · 공통 저장 기준 · 데이터 검증 기준)
입력: 없음 (tasks.py · views.py 가 이 모델로 저장·조회)
다음: migrations/ → PostgreSQL
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Device(models.Model):
    """검사 장치 1대 = 1줄. 컨베이어 자동 운전 상태(run_state)를 함께 저장한다."""

    class RunState(models.TextChoices):
        RUNNING = "RUNNING", "운전 중"
        STOPPED = "STOPPED", "정지"

    device_id = models.BigAutoField(primary_key=True)
    device_name = models.CharField(max_length=100)
    device_type = models.CharField(max_length=50)
    last_seen_at = models.DateTimeField(null=True, blank=True)
    run_state = models.CharField(max_length=8, choices=RunState.choices, default=RunState.STOPPED)
    # 자동 검사 요청자: Celery 타이머에는 로그인한 사람이 없으므로 [시작]을 누른 사람으로 기록한다
    run_started_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                       on_delete=models.SET_NULL, related_name="started_devices")

    background_frame = models.BinaryField(null=True, blank=True)
    product_present = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(run_state__in=["RUNNING", "STOPPED"]), name="device_run_state_valid"),
        ]

    def __str__(self):
        return f"{self.device_name} ({self.run_state})"


class AIModel(models.Model):
    """AI 모델 버전 1개 = 1줄. 새 버전은 새 줄로 등록해 과거 결과가 당시 버전을 가리키게 한다."""

    ai_model_id = models.BigAutoField(primary_key=True)
    model_name = models.CharField(max_length=100)
    version = models.CharField(max_length=50)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["model_name", "version"], name="aimodel_name_version_unique"),
        ]

    def __str__(self):
        return f"{self.model_name} {self.version}"


class InspectionJob(models.Model):
    """검사 요청 1건 = 이미지 1장 = 1줄. FAILED 여도 요청 기록은 남는다."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "대기"
        RUNNING = "RUNNING", "처리 중"
        SUCCESS = "SUCCESS", "완료"
        FAILED = "FAILED", "실패"

    job_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="inspection_jobs")
    image_ref = models.TextField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    requested_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True, db_index=True)   # 작업 실패율 기준 시각
    failure_reason = models.TextField(null=True, blank=True)
    ai_http_ms = models.PositiveIntegerField(null=True, blank=True)            # FastAPI 호출~응답 시간

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["PENDING", "RUNNING", "SUCCESS", "FAILED"]), name="job_status_valid"),
        ]

    def __str__(self):
        return f"{self.job_id} {self.status}"


DECISIONS = ["OK", "NG", "UNKNOWN"]


class InferenceEvent(models.Model):
    """검사 결과 1건 = 요청 1건당 최대 1줄. 최초 AI 판정과 관리자 재검토를 함께 보관한다."""

    class Decision(models.TextChoices):
        OK = "OK", "정상"
        NG = "NG", "불량"
        UNKNOWN = "UNKNOWN", "판정 불가"

    event_id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.OneToOneField(InspectionJob, on_delete=models.PROTECT, related_name="event")  # UNIQUE → 재전송 중복 방지
    device = models.ForeignKey(Device, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    ai_model = models.ForeignKey(AIModel, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    decision = models.CharField(max_length=8, choices=Decision.choices)   # 최초 AI 판정 (KPI 기준)
    reasons = models.JSONField(default=list, blank=True)
    rule_version = models.CharField(max_length=50)
    recorded_at = models.DateTimeField(auto_now_add=True, db_index=True)  # 날짜별 조회 인덱스

    review_decision = models.CharField(max_length=8, choices=Decision.choices, null=True, blank=True)
    review_note = models.TextField(null=True, blank=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="reviewed_events")
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(decision__in=DECISIONS), name="event_decision_valid"),
            models.CheckConstraint(condition=Q(review_decision__isnull=True) | Q(review_decision__in=DECISIONS),
                                   name="event_review_decision_valid"),
        ]

    @property
    def is_reviewed(self) -> bool:
        return self.reviewed_at is not None

    def __str__(self):
        return f"{self.event_id} {self.decision}"


class DetectionResult(models.Model):
    """검출 이물 1개 = 1줄. 같은 검사의 이물들은 같은 event 를 공유한다."""

    detection_id = models.BigAutoField(primary_key=True)
    event = models.ForeignKey(InferenceEvent, on_delete=models.CASCADE, related_name="detections")
    defect_type = models.CharField(max_length=50, db_index=True)   # 모델 영문 클래스 코드 (예: plastic)
    x_min = models.IntegerField()
    y_min = models.IntegerField()
    x_max = models.IntegerField()
    y_max = models.IntegerField()
    confidence = models.FloatField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(x_min__gte=0) & Q(x_min__lt=F("x_max")), name="det_x_range"),
            models.CheckConstraint(condition=Q(y_min__gte=0) & Q(y_min__lt=F("y_max")), name="det_y_range"),
            models.CheckConstraint(condition=Q(confidence__isnull=True) | Q(confidence__gte=0, confidence__lte=1),
                                   name="det_confidence_0_1"),
        ]

    def __str__(self):
        return f"{self.defect_type} ({self.x_min},{self.y_min})-({self.x_max},{self.y_max})"
