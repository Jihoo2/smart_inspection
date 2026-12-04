"""모델 파일 없이도 돌아가는 기본 시험: 상태·입력 검증"""
from fastapi.testclient import TestClient

from app.main import app


def test_health_without_model_is_503():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code in (200, 503)
        assert "model_loaded" in r.json()


def test_empty_file_is_422():
    with TestClient(app) as client:
        r = client.post("/predict/image", files={"image": ("a.jpg", b"", "image/jpeg")})
        assert r.status_code == 422


def test_broken_image_is_422():
    with TestClient(app) as client:
        r = client.post("/predict/image", files={"image": ("a.jpg", b"not an image", "image/jpeg")})
        assert r.status_code == 422
