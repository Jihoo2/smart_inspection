"""YOLO 모델 로드·추론. DB 접근 없이 예측만 담당한다."""
import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np

MODEL_PATH = Path(os.environ.get("MODEL_PATH", "/models/best.pt"))
MODEL_NAME = os.environ.get("MODEL_NAME", "kimchi-yolo")
MODEL_VERSION = os.environ.get("MODEL_VERSION", "v1")
PREDICT_CONF = float(os.environ.get("PREDICT_CONF", "0.25"))  # 후보 검출 하한. 최종 판정 기준은 Django 쪽

# 모델 class 이름 → 팀 공통 코드. 모델 클래스 이름이 다르면 여기만 고친다.
CLASS_MAP = {"plastic": "plastic", "leaf": "leaf", "branch": "branch"}

_model = None
_load_error = None
_lock = threading.Lock()  # 동시 요청에서 모델 상태가 섞이지 않게


def load_model():
    """서버 시작 시 한 번 로드. 파일이 없으면 오류를 기록하고 /health 에서 알린다."""
    global _model, _load_error
    if not MODEL_PATH.exists():
        _load_error = f"모델 파일 없음: {MODEL_PATH}"
        return
    try:
        from ultralytics import YOLO

        _model = YOLO(str(MODEL_PATH))
        _load_error = None
    except Exception as exc:  # 버전 불일치 등
        _model = None
        _load_error = f"모델 로드 실패: {exc}"


def status() -> dict:
    return {
        "model_name": MODEL_NAME,
        "version": MODEL_VERSION,
        "model_path": str(MODEL_PATH),
        "model_loaded": _model is not None,
        "error": _load_error,
        "classes": dict(_model.names) if _model is not None else None,
    }


def decode_image(data: bytes):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return img  # 읽지 못하면 None


def blur_score(img) -> float:
    """라플라시안 분산. 값이 작을수록 흐림. UNKNOWN 판정의 근거 값."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def predict(img) -> dict:
    if _model is None:
        raise RuntimeError(_load_error or "모델이 준비되지 않았습니다")
    h, w = img.shape[:2]
    t0 = time.perf_counter()
    with _lock:
        result = _model.predict(img, conf=PREDICT_CONF, verbose=False)[0]
    infer_ms = (time.perf_counter() - t0) * 1000
    detections = []
    for box, conf, cls in zip(result.boxes.xyxy, result.boxes.conf, result.boxes.cls):
        raw_name = _model.names[int(cls)]
        x_min, y_min, x_max, y_max = (int(round(float(v))) for v in box)   # 원본 이미지 왼쪽 위 기준 픽셀
        detections.append({
            "defect_type": CLASS_MAP.get(raw_name, raw_name),
            "confidence": round(float(conf), 4),
            "x_min": x_min, "y_min": y_min, "x_max": x_max, "y_max": y_max,
        })
    return {
        "model_name": MODEL_NAME,
        "version": MODEL_VERSION,
        "image_width": w,
        "image_height": h,
        "blur_score": round(blur_score(img), 1),
        "detections": detections,
        "infer_ms": round(infer_ms, 1),
        "is_mock": False,
    }
