"""[파이프라인 ⑥] 집계 화면 · API — 저장된 검사 결과를 세어서 보여 준다. DB 는 읽기만 한다."""
from datetime import date, datetime, timedelta

from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import render
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts.permissions import is_admin
from inspections.models import DetectionResult, InferenceEvent, InspectionJob

from .kpi import defect_rate, fail_rate, unknown_rate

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
