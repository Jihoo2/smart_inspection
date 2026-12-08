"""[파이프라인 ⑥] 집계 화면 · API — 저장된 검사 결과를 세어서 보여 준다. DB 는 읽기만 한다."""
from datetime import date, datetime, timedelta

from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone
import httpx
from django.conf import settings
from django.db import connection
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts.permissions import is_admin
from inspections.models import DetectionResult, Device, InferenceEvent, InspectionJob

from .kpi import defect_rate, fail_rate, unknown_rate
from .mart import build_mart

# 화면에 보여 줄 이물 이름 (모델 클래스 코드 → 한글). 모르는 코드는 코드 그대로 보여 준다
DEFECT_LABELS = {
    "leaf_paper": "잎·종이",
    "plastic_stone_metal": "플라스틱·돌·금속",
    "branch": "나뭇가지",
    "insect": "벌레",
    "disease_browning": "갈변",
}


@login_required
@user_passes_test(is_admin)
def index(request):
    """관리자 통계 대시보드. 데이터 연결은 STEP 09에서."""
    return render(request, "dashboard/index.html")


@api_view(["GET"])
def stats_today(request):
    """기능: 오늘(한국 시간 0시부터) 검사 건수와 비율. 근무자 화면의 '금일 검사 현황' 칸에 사용."""
    # ① 오늘 시작 시각 (DB 는 UTC 로 저장되어 있지만 한국 시간 0시 기준으로 자른다)
    today_start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)

    # ② 판정 건수: 오늘 저장된 결과(InferenceEvent)를 판정별로 센다
    c = InferenceEvent.objects.filter(recorded_at__gte=today_start).aggregate(
        ok=Count("pk", filter=Q(decision="OK")),
        ng=Count("pk", filter=Q(decision="NG")),
        unknown=Count("pk", filter=Q(decision="UNKNOWN")),
    )

    # ③ 실패 건수: 오늘 끝난 요청 중 FAILED (판정이 없으므로 위 판정 건수에는 들어가지 않음)
    failed = InspectionJob.objects.filter(status="FAILED", finished_at__gte=today_start).count()

    # ④ 응답 (비율은 kpi.py 계산식 그대로, 분모 0 이면 null → 화면에서 N/A)
    success = c["ok"] + c["ng"] + c["unknown"]
    return Response({
        "date": today_start.date(),
        "total": success,
        "ok": c["ok"],
        "ng": c["ng"],
        "unknown": c["unknown"],
        "failed": failed,
        "defect_rate": defect_rate(c["ok"], c["ng"]),
        "unknown_rate": unknown_rate(c["ok"], c["ng"], c["unknown"]),
        "fail_rate": fail_rate(success, failed),
    })


@api_view(["GET"])
def stats_daily(request):
    """기능: 최근 N일(기본 7일) 날짜별 판정 건수. 관리자 화면의 일별 추이 그래프에 사용."""
    # ① 기간: ?days= (1~31, 기본 7). 오늘 포함, 한국 시간 날짜 기준
    try:
        days = min(max(int(request.query_params.get("days", 7)), 1), 31)
    except ValueError:
        return Response({"detail": "days 는 숫자여야 합니다"}, status=400)
    today = timezone.localdate()
    first_day = today - timedelta(days=days - 1)
    start = timezone.make_aware(datetime.combine(first_day, datetime.min.time()))

    # ② 날짜(한국 시간) × 판정별로 센다
    rows = (InferenceEvent.objects.filter(recorded_at__gte=start)
            .annotate(day=TruncDate("recorded_at", tzinfo=timezone.get_current_timezone()))
            .values("day")
            .annotate(ok=Count("pk", filter=Q(decision="OK")),
                      ng=Count("pk", filter=Q(decision="NG")),
                      unknown=Count("pk", filter=Q(decision="UNKNOWN"))))
    by_day = {r["day"]: r for r in rows}

    # ③ 검사가 없던 날도 0 으로 채워서 날짜 순서대로 (그래프 x축이 비지 않게)
    result = []
    for i in range(days):
        d = first_day + timedelta(days=i)
        r = by_day.get(d, {})
        result.append({"date": d, "ok": r.get("ok", 0), "ng": r.get("ng", 0), "unknown": r.get("unknown", 0)})
    return Response(result)


@api_view(["GET"])
def stats_defect_types(request):
    """기능: 하루 동안 NG 판정에서 나온 이물 종류별 개수. 관리자 화면의 유형별 그래프에 사용."""
    # ① 날짜: ?date=YYYY-MM-DD (기본 오늘, 한국 시간)
    try:
        day = date.fromisoformat(request.query_params["date"]) if "date" in request.query_params \
            else timezone.localdate()
    except ValueError:
        return Response({"detail": "date 는 YYYY-MM-DD 형식이어야 합니다"}, status=400)
    start = timezone.make_aware(datetime.combine(day, datetime.min.time()))
    end = start + timedelta(days=1)

    # ② 그날 NG 판정의 이물 박스만 센다 (판정 근거 박스만 저장하므로 파·고추는 들어 있지 않음)
    rows = (DetectionResult.objects
            .filter(event__decision="NG", event__recorded_at__gte=start, event__recorded_at__lt=end)
            .values("defect_type")
            .annotate(count=Count("pk"), images=Count("event", distinct=True))
            .order_by("-count"))

    # ③ 한글 이름을 붙여서 응답 (count = 이물 개수, images = 그 이물이 나온 사진 수)
    return Response([{
        "defect_type": r["defect_type"],
        "label": DEFECT_LABELS.get(r["defect_type"], r["defect_type"]),
        "count": r["count"],
        "images": r["images"],
    } for r in rows])


@api_view(["GET"])
def system_health(request):
    """기능: 관리자 운영 현황 — FastAPI · DB · Celery · 컨베이어 상태를 한 번에 확인한다. (관리자만)"""
    if not is_admin(request.user):
        return Response({"detail": "관리자만 볼 수 있습니다"}, status=403)

    # ① FastAPI: /health 응답과 모델 준비 여부
    try:
        r = httpx.get(f"{settings.AI_SERVICE_URL}/health", timeout=2).json()
        fastapi = {"ok": r.get("model_loaded", False), "detail": r.get("status"),
                   "model": f"{r.get('model_name')} {r.get('version')}"}
    except httpx.HTTPError as exc:
        fastapi = {"ok": False, "detail": f"연결 실패: {exc.__class__.__name__}"}

    # ② PostgreSQL: 간단한 쿼리 1번
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        postgres = {"ok": True, "detail": "connected"}
    except Exception as exc:
        postgres = {"ok": False, "detail": str(exc)[:100]}

    # ③ Celery: 작업자(worker)가 응답하는지 (1초 안에)
    try:
        from config.celery import app
        replies = app.control.inspect(timeout=1).ping() or {}
        celery = {"ok": bool(replies), "detail": f"worker {len(replies)}개 응답"}
    except Exception as exc:
        celery = {"ok": False, "detail": f"연결 실패: {exc.__class__.__name__}"}

    # ④ 컨베이어: 운전 상태와 마지막 검사 시각
    device = Device.objects.filter(pk=1).first()
    last_job = InspectionJob.objects.order_by("-requested_at").first()
    conveyor = {
        "ok": device is not None,
        "run_state": device.run_state if device else None,
        "last_inspection_at": last_job.requested_at if last_job else None,
    }

    # ⑤ 응답
    return Response({"fastapi": fastapi, "postgres": postgres, "celery": celery, "conveyor": conveyor})


@api_view(["POST"])
def mart_build(request):
    """기능: 기간을 받아 Data Mart 파일을 만들고 생성 기록(MartSnapshot)을 돌려준다. (관리자만)"""
    # ① 관리자만
    if not is_admin(request.user):
        return Response({"detail": "관리자만 생성할 수 있습니다"}, status=403)

    # ② 기간 확인 (YYYY-MM-DD, 시작 ≤ 끝)
    try:
        period_start = date.fromisoformat(request.data["period_start"])
        period_end = date.fromisoformat(request.data["period_end"])
    except (KeyError, ValueError):
        return Response({"detail": "period_start, period_end 를 YYYY-MM-DD 로 보내 주세요"}, status=400)
    if period_end < period_start:
        return Response({"detail": "period_end 가 period_start 보다 빠릅니다"}, status=400)

    # ③ 생성 (mart.py) → ④ 응답
    snap = build_mart(period_start, period_end)
    return Response({
        "snapshot_id": snap.snapshot_id,
        "generated_at": snap.generated_at,
        "period_start": snap.period_start,
        "period_end": snap.period_end,
        "source_count": snap.source_count,
        "output_dir": snap.output_dir,
        "summary": snap.summary,
    }, status=201)
