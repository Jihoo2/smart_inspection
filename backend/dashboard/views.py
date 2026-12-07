"""[파이프라인 ⑥] 집계 화면 · API — 저장된 검사 결과를 세어서 보여 준다. DB 는 읽기만 한다."""
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from accounts.permissions import is_admin
from inspections.models import InferenceEvent, InspectionJob

from .kpi import defect_rate, fail_rate, unknown_rate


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
