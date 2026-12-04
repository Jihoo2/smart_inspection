# API 계약표

> 확정 전 초안. 확정 후에는 주소·필드명을 임의로 바꾸지 않는다. 바꿀 때는 11_설계변경이력에 기록.

| 호출 | 메서드·URL | 요청 | 응답 | 담당 |
|---|---|---|---|---|
| 로그인 | POST /accounts/login/ | username, password, role(worker/admin) | 역할 불일치 시 안내 | |
| 컨베이어 시작 | POST /api/v1/conveyor/start/ | — | {is_running} | |
| 컨베이어 중지 | POST /api/v1/conveyor/stop/ | — | {is_running} | |
| 최신 검사 | GET /api/v1/inspections/latest/ | — | job_id, status, image_url, decision, detections[], error_message, is_mock | |
| 당일 집계 | GET /api/v1/stats/today/ | — | total, ok, ng, unknown, 비율(N/A=null) | |
| 7일 집계 | GET /api/v1/stats/daily/?days=7 | — | [{date, ok, ng, unknown}] | |
| 유형별 | GET /api/v1/stats/defect-types/?date= | — | [{defect_type, label, count}] | |
| 운영 상태 | GET /api/v1/system/health/ | — | {fastapi, postgres, celery, conveyor} | |
| Mart 생성 | POST /api/v1/marts/build/ | date_from, date_to | MartSnapshot | |
| (내부) AI 추론 | POST http://fastapi:8001/predict/image | image 파일 | 아래 형식 | |
| (내부) AI 상태 | GET http://fastapi:8001/health | — | status, model_loaded, classes | |

## AI 추론 응답 형식 (FastAPI → Django)
```json
{
  "model_key": "kimchi-yolo-v1",
  "image_width": 1280, "image_height": 720,
  "blur_score": 152.3,
  "detections": [{"class_name": "plastic", "confidence": 0.87, "bbox_xyxy": [412.0, 188.5, 470.2, 240.1]}],
  "infer_ms": 23.4,
  "is_mock": false
}
```
