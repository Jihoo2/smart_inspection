# 모델 파일 위치

- 여기에 학습된 YOLO 가중치를 `best.pt` 로 둔다. (Git에는 올리지 않음)
- docker compose 에서 이 폴더가 컨테이너의 `/models` 에 읽기 전용으로 연결된다.
- 모델을 바꾸면 `.env` 의 `MODEL_VERSION` 도 바꾸고, 학습 데이터·클래스·평가 점수를 docs 에 기록한다.
- 클래스 이름은 plastic / leaf / branch 로 맞춘다 (다르면 app/model.py 의 CLASS_MAP 수정).
