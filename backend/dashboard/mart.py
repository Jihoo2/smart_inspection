"""[파이프라인 ⑦] Data Mart 생성 — 운영 DB 를 기간 단위로 꺼내 분석용 파일로 저장한다.

Raw     : DB 에서 꺼낸 그대로 (결과 1건 = 1줄)
Staging : 한국 날짜 · 최종 판정(재검토 반영) 을 붙여 정리
Mart    : 날짜별 요약, 이물 종류별 요약 (관리자 · 분석용)
저장 위치: settings.LAKEHOUSE_DIR / <생성 시각> / raw · staging · mart
운영 DB 는 읽기만 한다. 생성 기록은 MartSnapshot 1줄.
"""
from datetime import datetime, timedelta

import pandas as pd
from django.conf import settings
from django.utils import timezone

from inspections.models import DetectionResult, InferenceEvent, InspectionJob

from .kpi import defect_rate, fail_rate, unknown_rate
from .models import MartSnapshot


def build_mart(period_start, period_end):
    """기능: 기간(날짜 포함) 동안의 검사 결과로 Raw · Staging · Mart 파일을 만들고 MartSnapshot 을 남긴다."""
    # ① 기간: 한국 시간 period_start 0시 ~ period_end 다음 날 0시
    start = timezone.make_aware(datetime.combine(period_start, datetime.min.time()))
    end = timezone.make_aware(datetime.combine(period_end + timedelta(days=1), datetime.min.time()))

    # ② Raw: 결과(InferenceEvent) 1건 = 1줄, 이물 박스 1개 = 1줄, 실패 요청 1건 = 1줄
    events = pd.DataFrame(list(InferenceEvent.objects.filter(recorded_at__gte=start, recorded_at__lt=end).values(
        "event_id", "job_id", "decision", "review_decision", "rule_version", "recorded_at")),
        columns=["event_id", "job_id", "decision", "review_decision", "rule_version", "recorded_at"])
    boxes = pd.DataFrame(list(DetectionResult.objects.filter(event__in=events["event_id"].tolist()).values(
        "event_id", "defect_type", "confidence")), columns=["event_id", "defect_type", "confidence"])
    failed = InspectionJob.objects.filter(status="FAILED", finished_at__gte=start, finished_at__lt=end).count()

    # ③ Staging: 한국 날짜, 최종 판정(재검토가 있으면 사람 판정, 없으면 AI 판정)
    staging = events.copy()
    staging["date"] = pd.to_datetime(staging["recorded_at"], utc=True).dt.tz_convert(
        settings.TIME_ZONE).dt.date
    staging["final_decision"] = staging["review_decision"].fillna(staging["decision"])
    staging = staging.astype({"event_id": str, "job_id": str})

    # ④ Mart 1: 날짜별 요약 (AI 원판정 기준 — KPI 정의서와 같음)
    daily = (staging.pivot_table(index="date", columns="decision", values="event_id", aggfunc="count", fill_value=0)
             .reindex(columns=["OK", "NG", "UNKNOWN"], fill_value=0).reset_index())
    daily.columns = ["date", "ok", "ng", "unknown"]

    # ⑤ Mart 2: 이물 종류별 요약 (NG 판정의 박스만)
    ng_ids = set(staging.loc[staging["decision"] == "NG", "event_id"])
    ng_boxes = boxes[boxes["event_id"].astype(str).isin(ng_ids)]
    defect_types = (ng_boxes.groupby("defect_type").agg(count=("event_id", "size"), images=("event_id", "nunique"))
                    .reset_index().sort_values("count", ascending=False))

    # ⑥ 파일 저장: <LAKEHOUSE_DIR>/<생성 시각>/raw · staging · mart
    out = settings.LAKEHOUSE_DIR / timezone.localtime().strftime("%Y%m%d_%H%M%S")
    for sub in ("raw", "staging", "mart"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    events.astype({"event_id": str, "job_id": str}).to_csv(out / "raw" / "events.csv", index=False)
    boxes.astype({"event_id": str}).to_csv(out / "raw" / "detections.csv", index=False)
    staging.to_csv(out / "staging" / "events.csv", index=False)
    daily.to_csv(out / "mart" / "daily.csv", index=False)
    defect_types.to_csv(out / "mart" / "defect_types.csv", index=False)

    # ⑦ 요약 + 생성 기록 1줄
    ok, ng, unknown = (int((staging["decision"] == d).sum()) for d in ("OK", "NG", "UNKNOWN"))
    summary = {
        "ok": ok, "ng": ng, "unknown": unknown, "failed": failed,
        "reviewed": int(staging["review_decision"].notna().sum()),
        "defect_rate": defect_rate(ok, ng),
        "unknown_rate": unknown_rate(ok, ng, unknown),
        "fail_rate": fail_rate(ok + ng + unknown, failed),
        "defect_types": {r["defect_type"]: int(r["count"]) for _, r in defect_types.iterrows()},
    }
    return MartSnapshot.objects.create(period_start=period_start, period_end=period_end,
                                       source_count=len(staging), output_dir=str(out), summary=summary)
