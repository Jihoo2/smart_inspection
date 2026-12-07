"""[파이프라인 ①] 화면 · API 입구 — 요청을 받아 DB 상태만 바꾸고 응답한다.

검사 자체는 하지 않는다. 운전 상태를 RUNNING 으로 바꾸면 Celery 타이머(tasks.conveyor_tick)가 검사한다.
"""
from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Device, InspectionJob
from .serializers import DetectionSerializer

MOCK_DEVICE = {"device_name": "모의 컨베이어", "device_type": "mock_conveyor"}  # 장치 1대 가정 (device_id=1)


@login_required
def worker_view(request):
    """근무자 화면 — 컨베이어 자동검사."""
    return render(request, "inspections/worker.html")


@api_view(["POST"])
def conveyor_start(request):
    """기능: 자동 검사 시작. 운전 상태와 시작한 사람을 기록한다."""
    # ① 장치 가져오기 (없으면 모의 컨베이어 1대 생성)
    device, _ = Device.objects.get_or_create(pk=1, defaults=MOCK_DEVICE)
    # ② 운전 중으로 변경 + 시작자 기록 (이후 자동 검사 요청은 이 사람 이름으로 남는다)
    device.run_state = Device.RunState.RUNNING
    device.run_started_by = request.user
    device.save(update_fields=["run_state", "run_started_by"])
    # ③ 응답
    return Response({"device_id": device.pk, "run_state": device.run_state})


@api_view(["POST"])
def conveyor_stop(request):
    """기능: 자동 검사 중지. 진행 중인 검사 1건은 끝까지 처리되고, 다음 주기부터 멈춘다."""
    # ① 장치 가져오기
    device, _ = Device.objects.get_or_create(pk=1, defaults=MOCK_DEVICE)
    # ② 정지로 변경 (시작자 기록은 다음 시작 때 덮어씀)
    device.run_state = Device.RunState.STOPPED
    device.background_frame = None
    device.product_present = False
    device.save(update_fields=["run_state", "background_frame", "product_present"])
    # ③ 응답
    return Response({"device_id": device.pk, "run_state": device.run_state})


@api_view(["GET"])
def latest_inspection(request):
    """기능: 가장 최근 검사 1건을 화면에 보여 줄 JSON 으로 돌려준다. (근무자 화면의 이미지 · 결과 칸)"""
    # ① 가장 최근 검사 요청 1건 (없으면 404)
    job = InspectionJob.objects.order_by("-requested_at").first()
    if job is None:
        return Response({"detail": "아직 검사 기록이 없습니다"}, status=404)

    # ② 판정 결과 (FAILED 면 결과가 없으므로 비워 둔다)
    event = getattr(job, "event", None)
    decision = event.decision if event else None
    reasons = event.reasons if event else []
    detections = DetectionSerializer(event.detections.all(), many=True).data if event else []

    # ③ 응답 (필드 이름은 API 계약표와 같게)
    return Response({
        "job_id": str(job.job_id),
        "status": job.status,
        "image_url": f"/api/v1/inspections/{job.job_id}/image/",
        "decision": decision,
        "reasons": reasons,
        "detections": detections,
        "failure_reason": job.failure_reason,
        "requested_at": job.requested_at,
        "finished_at": job.finished_at,
    })


@login_required
def inspection_image(request, job_id):
    """기능: 검사에 쓴 사진 파일을 그대로 돌려준다. 화면에서 <img src="image_url"> 로 사용."""
    # ① 검사 요청 찾기 (없으면 404)
    job = get_object_or_404(InspectionJob, pk=job_id)

    # ② 파일 확인: /data 폴더 안의 파일만 보여 준다 (다른 경로는 막기)
    data_root = Path(settings.CONVEYOR_IMAGE_DIR).parent.resolve()
    path = Path(job.image_ref).resolve()
    if not path.is_relative_to(data_root) or not path.is_file():
        raise Http404("이미지 파일이 없습니다")

    # ③ 파일 그대로 응답
    return FileResponse(open(path, "rb"))
