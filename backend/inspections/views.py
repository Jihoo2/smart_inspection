"""[파이프라인 ①] 화면 · API 입구 — 요청을 받아 DB 상태만 바꾸고 응답한다.

검사 자체는 하지 않는다. 운전 상태를 RUNNING 으로 바꾸면 Celery 타이머(tasks.conveyor_tick)가 검사한다.
"""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Device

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
    device.save(update_fields=["run_state"])
    # ③ 응답
    return Response({"device_id": device.pk, "run_state": device.run_state})
