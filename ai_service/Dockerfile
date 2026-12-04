FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# torch/torchvision 은 같은 CPU 저장소에서 함께 설치 (빌드 불일치 방지)
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
# ultralytics 가 화면용 opencv-python 을 같이 설치함 → 지우고 서버용(headless)만 남김
#  (두 패키지가 같은 cv2 폴더를 쓰므로 headless 를 다시 설치해야 cv2 가 남는다)
RUN pip install --no-cache-dir -r requirements.txt \
 && pip uninstall -y opencv-python \
 && pip install --no-cache-dir --force-reinstall --no-deps opencv-python-headless
COPY app ./app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]