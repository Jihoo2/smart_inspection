from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from . import model

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    model.load_model()  # 시작할 때 한 번만 로드
    yield


app = FastAPI(title="smart_inspection AI service", lifespan=lifespan)


@app.get("/health")
def health():
    st = model.status()
    # 모델이 없으면 503 → docker healthcheck 와 Django 운영 상태에서 '점검 필요'
    return JSONResponse({"status": "ok" if st["model_loaded"] else "not_ready", **st},
                        status_code=200 if st["model_loaded"] else 503)


@app.post("/predict/image")
async def predict_image(image: UploadFile = File(...)):
    data = await image.read()
    if not data:
        raise HTTPException(status_code=422, detail="빈 파일입니다")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=422, detail="파일이 너무 큽니다")
    img = model.decode_image(data)
    if img is None:
        raise HTTPException(status_code=422, detail="이미지를 읽을 수 없습니다")
    try:
        return model.predict(img)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
