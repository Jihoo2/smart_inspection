# API 계약표

> 확정 전 초안. 확정 후에는 주소·필드명을 임의로 바꾸지 않는다. 바꿀 때는 11_설계변경이력에 기록.

| 호출 | 메서드·URL | 요청 | 응답 | 담당 |
|---|---|---|---|---|
| 로그인 | POST /accounts/login/ | username, password, role(worker/admin) | 역할 불일치 시 안내 | |
| 컨베이어 시작 | POST /api/v1/conveyor/start/ | — | {device_id, run_state} | 김성환 |
| 컨베이어 중지 | POST /api/v1/conveyor/stop/ | — | {device_id, run_state} | 김성환 |
| 최신 검사 | GET /api/v1/inspections/latest/ | — | job_id, status, image_url, decision, reasons, detections[], failure_reason, requested_at, finished_at (기록 없으면 404) | 김성환 |
| 검사 사진 | GET /api/v1/inspections/{job_id}/image/ | — | 이미지 파일 (image_url 이 가리키는 주소) | 김성환 |
| 검사 목록 · 재검토 대상 | GET /api/v1/inspections/?decision=UNKNOWN&reviewed=false | — | {count, next, previous, results[event_id, job_id, image_url, decision, reasons, detections, rule_version, recorded_at, review_*]} (20건씩) | 김성환 |
| 재검토 저장 | PATCH /api/v1/inspections/{event_id}/review/ | review_decision(OK·NG), review_note | 저장된 결과. 관리자만(403), 이미 재검토 409, 값 오류 400. decision 은 그대로 | 김성환 |
| 당일 집계 | GET /api/v1/stats/today/ | — | date, total, ok, ng, unknown, failed, defect_rate, unknown_rate, fail_rate (분모 0이면 null) | 김성환 |
| 7일 집계 | GET /api/v1/stats/daily/?days=7 | days 1~31 (기본 7) | [{date, ok, ng, unknown}] 오래된 날부터, 검사 없는 날은 0 | 김성환 |
| 유형별 | GET /api/v1/stats/defect-types/?date=YYYY-MM-DD | date (기본 오늘) | [{defect_type, label, count, images}] NG 판정 박스만, 많은 순 | 김성환 |
| 운영 상태 | GET /api/v1/system/health/ | — | {fastapi{ok,detail,model}, postgres{ok,detail}, celery{ok,detail}, conveyor{ok,run_state,last_inspection_at}} 관리자만 | 김성환 |
| Mart 생성 | POST /api/v1/marts/build/ | period_start, period_end (YYYY-MM-DD) | 201 {snapshot_id, generated_at, period_*, source_count, output_dir, summary} 관리자만, 기간 오류 400 | 김성환 |
| (내부) AI 추론 | POST http://fastapi:8001/predict/image | image 파일 | 아래 형식 | |
| (내부) AI 상태 | GET http://fastapi:8001/health | — | status, model_name, version, model_loaded, classes | |

## AI 추론 응답 형식 (FastAPI → Django)
```json
{
  "model_name": "kimchi-yolo", "version": "v1",
  "image_width": 1280, "image_height": 720,
  "blur_score": 152.3,
  "detections": [{"defect_type": "plastic_stone_metal", "confidence": 0.87, "x_min": 412, "y_min": 188, "x_max": 470, "y_max": 240}],
  "infer_ms": 23.4,
  "is_mock": false
}
```
- 필드 이름은 DB 컬럼(DetectionResult, AIModel)과 같다. 좌표는 원본 이미지 왼쪽 위 기준 정수 픽셀.
- defect_type 은 모델 클래스 이름 그대로: 0 leaf_paper, 1 plastic_stone_metal, 2 branch, 3 insect, 4 rubber_glove_unused(미사용), 5 disease_browning, 6 green_onion_pepper. FastAPI 는 모두 돌려주고, NG로 셀 클래스는 Django 판정에서 정한다 (제안: 0~3만 이물, 5 갈변은 품질 결함·교과 8 육안 검사, 6 파·고추는 재료라 제외).
- image_width·image_height 는 DB에 저장하지 않고, 저장 전 좌표 범위 확인에만 쓴다 (STEP 06 검증 기준 2).
