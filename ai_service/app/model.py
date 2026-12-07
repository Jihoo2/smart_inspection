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
IMGSZ = int(os.environ.get("IMGSZ", "960"))  # 교과 8 최종 모델(EXP001) 학습 크기와 같아야 한다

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


def warmup():
    """첫 추론의 초기화 지연(약 1초)을 서버 시작 때 미리 치른다. 모델이 없으면 건너뜀."""
    if _model is not None:
        with _lock:
            _model.predict(np.zeros((IMGSZ, IMGSZ, 3), np.uint8), imgsz=IMGSZ, verbose=False)


def status() -> dict:
    return {
        "model_name": MODEL_NAME,
        "version": MODEL_VERSION,
        "imgsz": IMGSZ,
        "model_path": str(MODEL_PATH),
        "model_loaded": _model is not None,
        "error": _load_error,
        "classes": dict(_model.names) if _model is not None else None,
    }


def decode_image(data: bytes):
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    return img  # 읽지 못하면 None


def blur_score(img) -> float:
    """라플라시안 분산. 값이 작을수록 흐림. UNKNOWN 판정의 근거 값.
    모델이 보는 크기(긴 변 IMGSZ)로 줄인 뒤 계산해서 카메라 해상도가 달라도 같은 기준을 쓴다."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    scale = IMGSZ / max(gray.shape)
    if scale < 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def predict(img) -> dict:
    if _model is None:
        raise RuntimeError(_load_error or "모델이 준비되지 않았습니다")
    h, w = img.shape[:2]
    t0 = time.perf_counter()
    with _lock:
        result = _model.predict(img, conf=PREDICT_CONF, imgsz=IMGSZ, verbose=False)[0]
    infer_ms = (time.perf_counter() - t0) * 1000
    detections = []
    for box, conf, cls in zip(result.boxes.xyxy, result.boxes.conf, result.boxes.cls):
        x_min, y_min, x_max, y_max = (int(round(float(v))) for v in box)   # 원본 이미지 왼쪽 위 기준 픽셀
        detections.append({
            "defect_type": _model.names[int(cls)],   # 모델 클래스 이름 그대로 (교과 8 기준, 임의 변경 금지)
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
