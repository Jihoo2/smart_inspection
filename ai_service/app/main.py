from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, UploadFile

from . import model

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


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
