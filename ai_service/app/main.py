import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Header, HTTPException, UploadFile

from . import model

MAX_UPLOAD_BYTES = 20 * 1024 * 1024

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("ai_service")


@asynccontextmanager
async def lifespan(app: FastAPI):
    model.load_model()  # 시작할 때 한 번만 로드
    model.warmup()      # 첫 요청이 느리지 않게 미리 한 번 추론
    yield


app = FastAPI(title="smart_inspection AI service", lifespan=lifespan)


@app.get("/health")
def health():
    # 서버가 살아 있으면 200. 모델 준비 여부는 status·model_loaded 로 알려 준다
    st = model.status()
    return {"status": "ok" if st["model_loaded"] else "not_ready", **st}


def reject(job_id: str, code: int, detail: str) -> HTTPException:
    """기능: 거절 사유를 job_id와 함께 로그로 남기고 돌려줄 오류를 만든다."""
    log.warning("job_id=%s status=%d reason=%s", job_id, code, detail)
    return HTTPException(status_code=code, detail=detail)


@app.post("/predict/image")
async def predict_image(image: UploadFile = File(...), x_job_id: str = Header("-")):
    """기능: F-02 이미지 1장 추론. Django 가 X-Job-Id 헤더를 보내면 같은 job_id 로 로그를 남긴다."""
    t0 = time.perf_counter()
    # ① 파일 읽기 · 크기 검사
    data = await image.read()
    if not data:
        raise reject(x_job_id, 422, "빈 파일입니다")
    if len(data) > MAX_UPLOAD_BYTES:
        raise reject(x_job_id, 422, "파일이 너무 큽니다")
    # ② 이미지 디코딩
    img = model.decode_image(data)
    if img is None:
        raise reject(x_job_id, 422, "이미지를 읽을 수 없습니다")
    # ③ 추론
    try:
        result = model.predict(img)
    except RuntimeError as exc:
        raise reject(x_job_id, 503, str(exc)) from exc
    # ④ 결과 로그 후 반환 (total_ms = 받은 뒤 디코딩·추론까지, infer_ms = 모델 추론만)
    log.info("job_id=%s status=200 size=%dx%d detections=%d blur=%.1f infer_ms=%.1f total_ms=%.1f",
             x_job_id, result["image_width"], result["image_height"], len(result["detections"]),
             result["blur_score"], result["infer_ms"], (time.perf_counter() - t0) * 1000)
    return result
