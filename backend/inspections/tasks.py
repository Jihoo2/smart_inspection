"""[파이프라인 ②⑤] 검사 실행 — 요청 생성, AI 호출, 판정, 저장을 순서대로 묶는다.

입구 2개, 같은 함수 사용:
  - Celery beat 가 주기마다 conveyor_tick() 실행 (자동 운전)
  - python manage.py inspect_once 가 run_inspection() 을 직접 실행 (개발용 1회 검사)
다음: ai_client.call_ai → judge.judge → DB(InferenceEvent, DetectionResult)
"""
from datetime import timedelta
import os

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

import httpx
from .camera import fetch_snapshot, save_snapshot
from .ai_client import AIError, call_ai
from .judge import judge
from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
STUCK_SEC = 300  # 이 시간보다 오래 RUNNING 이면 멈춘 작업으로 보고 다음 검사를 막지 않는다


def pick_next_image():
    """기능: 모의 컨베이어 폴더에서 다음 이미지를 고른다. 파일 이름 순서대로 돌아가며 사용."""
    folder = settings.CONVEYOR_IMAGE_DIR
    images = sorted(p for p in folder.glob("*") if p.suffix.lower() in IMAGE_EXT)
    if not images:
        return None
    return images[InspectionJob.objects.count() % len(images)]

def create_camera_job(device_id, camera_url):
    from PIL import Image
    from .presence import center_frame, is_present

    with transaction.atomic():
        device = Device.objects.select_for_update().get(pk=device_id)
        if device.run_state != Device.RunState.RUNNING or not device.run_started_by_id:
            return None

        try:
            jpeg = fetch_snapshot(camera_url)
            current = center_frame(jpeg)
        except (httpx.HTTPError, OSError, ValueError):
            return None

        if device.background_frame is None:
            device.background_frame = current.tobytes()
            device.product_present = False
            device.save(update_fields=["background_frame", "product_present"])
            return None

        background = Image.frombytes("L", current.size, bytes(device.background_frame))
        present = is_present(background, current, device.product_present)
        if present == device.product_present:
            return None

        device.product_present = present
        device.last_seen_at = timezone.now()
        device.save(update_fields=["product_present", "last_seen_at"])
        if not present:
            return None

        image = save_snapshot(jpeg)
        return InspectionJob.objects.create(
            user_id=device.run_started_by_id,
            image_ref=str(image),
        )

@shared_task
def conveyor_tick(device_id=1):
    """기능: 검사 주기마다 '지금 검사해도 되는지' 확인하고 되면 1건 실행한다."""
    # ① 장치 상태 확인: 정지 상태면 건너뜀
    device = Device.objects.filter(pk=device_id).first()
    if device is None or device.run_state != Device.RunState.RUNNING:
        return "skip: stopped"
    if device.run_started_by is None:
        return "skip: no starter"

    # ② 이전 검사가 아직 진행 중이면 건너뜀 (오래 멈춘 작업은 무시)
    recent = timezone.now() - timedelta(seconds=STUCK_SEC)
    busy = InspectionJob.objects.filter(status__in=["PENDING", "RUNNING"], requested_at__gte=recent).exists()
    if busy:
        return "skip: busy"

    # ③ 카메라가 설정되어 있으면 카메라 사진으로 검사 (제품이 새로 들어왔을 때만 Job 생성)
    camera_url = os.getenv("CAMERA_SNAPSHOT_URL")
    if camera_url:
        job = create_camera_job(device.pk, camera_url)
        if job is None:
            return "skip: no camera job"
        return run_inspection(str(job.job_id), device_id=device.pk)

    # ③-2 카메라가 없으면 모의 컨베이어 폴더에서 이미지 고르기
    image = pick_next_image()
    if image is None:
        return "skip: no image"

    # ④ 검사 요청(Job) 생성 → 실행
    device.last_seen_at = timezone.now()
    device.save(update_fields=["last_seen_at"])
    job = InspectionJob.objects.create(user=device.run_started_by, image_ref=str(image))
    return run_inspection(str(job.job_id), device_id=device.pk)


@shared_task
def run_inspection(job_id, device_id=None):
    """기능: 검사 요청 1건을 끝까지 처리한다. PENDING → RUNNING → SUCCESS 또는 FAILED."""
    # ① PENDING 인 경우에만 RUNNING 으로 변경 (같은 작업이 두 번 실행되는 것 방지)
    changed = InspectionJob.objects.filter(pk=job_id, status="PENDING").update(status="RUNNING")
    if changed == 0:
        return "skip: not pending"
    job = InspectionJob.objects.get(pk=job_id)

    # ② AI 호출 (실패하면 FAILED + 사유 기록 후 끝)
    try:
        prediction, http_ms = call_ai(job.image_ref, job_id=job.job_id)
    except AIError as exc:
        job.status = "FAILED"
        job.failure_reason = exc.reason
        job.finished_at = timezone.now()
        job.save(update_fields=["status", "failure_reason", "finished_at"])
        return f"FAILED {exc.reason}"

    # ③ 좌표 확인: 이미지 밖으로 나간 박스는 저장하지 않고 실패 처리
    w, h = prediction.get("image_width"), prediction.get("image_height")
    for d in prediction.get("detections", []):
        inside = 0 <= d["x_min"] < d["x_max"] <= w and 0 <= d["y_min"] < d["y_max"] <= h
        if not inside:
            job.status = "FAILED"
            job.failure_reason = "invalid_bbox"
            job.finished_at = timezone.now()
            job.ai_http_ms = http_ms
            job.save(update_fields=["status", "failure_reason", "finished_at", "ai_http_ms"])
            return "FAILED invalid_bbox"

    # ④ 판정 (boxes = 판정 근거가 된 박스만)
    decision, reasons, boxes = judge(prediction)

    # ⑤ 저장: 모델 버전 · 결과 · 검출 · 요청 완료를 한 번에 (하나라도 실패하면 모두 취소)
    with transaction.atomic():
        ai_model, _ = AIModel.objects.get_or_create(
            model_name=prediction["model_name"], version=prediction["version"])
        event = InferenceEvent.objects.create(
            job=job, device_id=device_id, ai_model=ai_model, decision=decision, reasons=reasons,
            rule_version=settings.JUDGE["rule_version"])
        for d in boxes:                     # 사유에 적힌 박스만 저장 (파·고추 · 근거 아닌 후보 제외)
            DetectionResult.objects.create(
                event=event, defect_type=d["defect_type"], confidence=d.get("confidence"),
                x_min=d["x_min"], y_min=d["y_min"], x_max=d["x_max"], y_max=d["y_max"])
        job.status = "SUCCESS"
        job.finished_at = timezone.now()
        job.ai_http_ms = http_ms
        job.save(update_fields=["status", "finished_at", "ai_http_ms"])
    return f"SUCCESS {decision}"
