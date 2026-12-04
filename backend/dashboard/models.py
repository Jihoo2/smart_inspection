"""[단계] 저장 구조 — 집계 생성 이력
기준: 태형님 STEP 06 (MartSnapshot). Data Mart 파일 자체는 output_dir 에 저장한다.
다음: dashboard/mart.py 가 집계 후 1줄 기록
"""
from django.db import models
from django.db.models import F, Q


class MartSnapshot(models.Model):
    """통계 생성 1회 = 1줄. 특정 검사 결과와 FK 로 연결하지 않는다."""

    snapshot_id = models.BigAutoField(primary_key=True)
    generated_at = models.DateTimeField(auto_now_add=True)
    period_start = models.DateField()
    period_end = models.DateField()
    source_count = models.PositiveIntegerField()
    output_dir = models.TextField()
    summary = models.JSONField()

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(period_end__gte=F("period_start")), name="mart_period_valid"),
        ]

    def __str__(self):
        return f"{self.period_start}~{self.period_end} ({self.source_count}건)"
