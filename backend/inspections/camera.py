from pathlib import Path
from uuid import uuid4

import httpx
from django.conf import settings


def fetch_snapshot(camera_url):
    """카메라에서 JPEG 한 장을 읽는다."""
    response = httpx.get(camera_url, timeout=5)
    response.raise_for_status()
    data = response.content

    if not data.startswith(b"\xff\xd8\xff"):
        raise ValueError("카메라가 JPEG 이미지를 반환하지 않았습니다.")
    return data


def save_snapshot(data):
    """전달받은 사진을 저장하고 파일 경로를 반환한다."""
    folder = Path(settings.CONVEYOR_IMAGE_DIR).parent / "camera_captures"
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / f"{uuid4().hex}.jpg"
    path.write_bytes(data)
    return path


def capture_snapshot(camera_url):
    """기존 자동 검사에서 사용하는 촬영·저장 함수."""
    return save_snapshot(fetch_snapshot(camera_url))