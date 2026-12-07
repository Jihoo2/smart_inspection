"""모델 파일 없이도 돌아가는 기본 시험: 상태·입력 검증"""
from fastapi.testclient import TestClient

from app.main import app


def test_health_without_model_is_not_ready():
    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert "model_loaded" in r.json()


def test_empty_file_is_422():
    with TestClient(app) as client:
        r = client.post("/predict/image", files={"image": ("a.jpg", b"", "image/jpeg")})
        assert r.status_code == 422


def test_broken_image_is_422():
    with TestClient(app) as client:
        r = client.post("/predict/image", files={"image": ("a.jpg", b"not an image", "image/jpeg")})
        assert r.status_code == 422


def test_reject_log_has_job_id(caplog):
    with TestClient(app) as client:
        client.post("/predict/image", files={"image": ("a.jpg", b"not an image", "image/jpeg")},
                    headers={"X-Job-Id": "job-123"})
    assert "job_id=job-123 status=422" in caplog.text
