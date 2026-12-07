"""[파이프라인 ③] AI 호출 — 이미지 파일을 읽어 FastAPI 에 보내고 예측 JSON 을 받는다.

입력: 이미지 경로 (tasks.py 가 넘겨줌)
출력: FastAPI 응답 dict + 걸린 시간(ms)
실패: AIError(사유 코드) 를 던진다 → tasks.py 가 Job 을 FAILED 로 기록
판정은 하지 않는다 (판정은 judge.py)
"""
import time
from pathlib import Path

import httpx
from django.conf import settings


class AIError(Exception):
    """AI 호출 실패. reason 은 InspectionJob.failure_reason 에 그대로 저장되는 짧은 코드."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason} {detail}".strip())
        self.reason = reason


def call_ai(image_path, job_id="-"):
    """기능: 이미지 1장을 FastAPI 로 보내 예측 결과를 받는다.
    job_id 를 X-Job-Id 헤더로 함께 보내서 Django · FastAPI 로그를 같은 ID 로 이어 본다."""
    # ① 이미지 파일 읽기
    path = Path(image_path)
    if not path.is_file():
        raise AIError("image_not_found", str(path))
    data = path.read_bytes()

    # ② FastAPI 로 전송 (연결 실패 · 시간 초과는 사유를 나눠 기록)
    url = f"{settings.AI_SERVICE_URL}/predict/image"
    headers = {"X-Job-Id": str(job_id)}   # FastAPI 로그에 같은 job_id 가 찍힌다
    t0 = time.perf_counter()
    try:
        r = httpx.post(url, files={"image": (path.name, data)}, headers=headers,
                       timeout=settings.AI_TIMEOUT_SEC)
    except httpx.TimeoutException:
        raise AIError("ai_timeout")
    except httpx.HTTPError as exc:
        raise AIError("ai_unreachable", str(exc))
    http_ms = int((time.perf_counter() - t0) * 1000)

    # ③ 응답 코드 확인 (422 = 이미지 문제, 503 = 모델 준비 안 됨)
    if r.status_code == 422:
        raise AIError("bad_image", r.text[:200])
    if r.status_code == 503:
        raise AIError("model_not_ready", r.text[:200])
    if r.status_code != 200:
        raise AIError("ai_error", f"HTTP {r.status_code}")

    # ④ 예측 JSON 과 걸린 시간 반환
    return r.json(), http_ms
