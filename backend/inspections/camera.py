from pathlib import Path
from uuid import uuid4

import httpx
from django.conf import settings


def capture_snapshot(camera_url):
    """카메라에서 JPEG 한 장을 받아 저장하고 파일 경로를 반환한다."""
    response = httpx.get(camera_url, timeout=5)
    response.raise_for_status()

    if not response.content.startswith(b"\xff\xd8\xff"):
        raise ValueError("카메라가 JPEG 이미지를 반환하지 않았습니다.")

    folder = Path(settings.CONVEYOR_IMAGE_DIR).parent / "camera_captures"
    folder.mkdir(parents=True, exist_ok=True)

    path = folder / f"{uuid4().hex}.jpg"
    path.write_bytes(response.content)
    return path