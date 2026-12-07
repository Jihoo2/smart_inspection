# 모델 파일 위치

- 여기에 학습된 YOLO 가중치를 `best.pt` 로 둔다. (Git에는 올리지 않음)
- docker compose 에서 이 폴더가 컨테이너의 `/models` 에 읽기 전용으로 연결된다.
- 모델을 바꾸면 `.env` 의 `MODEL_VERSION` 도 바꾸고, 학습 데이터·클래스·평가 점수를 docs 에 기록한다.
- 응답의 defect_type 은 모델 클래스 이름을 그대로 쓴다: leaf_paper, plastic_stone_metal, branch, insect, rubber_glove_unused, disease_browning, green_onion_pepper
- 추론 크기는 IMGSZ(기본 960, 교과 8 최종 모델 학습 크기)
