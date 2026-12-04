# ERD (STEP 06 물리 설계 기준)

> 작성: 차태형 (STEP 04~06) · 코드: `backend/inspections/models.py`, `backend/dashboard/models.py`

```mermaid
erDiagram
    USER ||--o{ INSPECTION_JOB : "요청 (user_id)"
    USER |o--o{ INFERENCE_EVENT : "재검토 (reviewer_id)"
    INSPECTION_JOB ||--o| INFERENCE_EVENT : "최종 결과 최대 1건"
    INFERENCE_EVENT ||--o{ DETECTION_RESULT : "검출 이물 0~N"
    DEVICE |o--o{ INFERENCE_EVENT : "발생 장치"
    AI_MODEL |o--o{ INFERENCE_EVENT : "추론 모델 버전"

    USER {
        int id PK
        varchar username UK
        varchar password
        bool is_staff "관리자 구분"
    }
    INSPECTION_JOB {
        uuid job_id PK
        int user_id FK
        text image_ref
        varchar status "PENDING RUNNING SUCCESS FAILED"
        timestamptz requested_at
        timestamptz finished_at "NULL 가능, INDEX"
        text failure_reason "NULL 가능"
        int ai_http_ms "NULL 가능, 0 이상"
    }
    INFERENCE_EVENT {
        uuid event_id PK
        uuid job_id FK "UNIQUE"
        bigint device_id FK "NULL 가능"
        bigint ai_model_id FK "NULL 가능"
        varchar decision "OK NG UNKNOWN"
        jsonb reasons "기본 []"
        varchar rule_version
        timestamptz recorded_at "INDEX"
        varchar review_decision "NULL 가능"
        text review_note "NULL 가능"
        int reviewer_id FK "NULL 가능"
        timestamptz reviewed_at "NULL 가능"
    }
    DETECTION_RESULT {
        bigint detection_id PK
        uuid event_id FK
        varchar defect_type
        int x_min
        int y_min
        int x_max
        int y_max
        double confidence "NULL 가능, 0~1"
    }
    DEVICE {
        bigint device_id PK
        varchar device_name
        varchar device_type
        timestamptz last_seen_at "NULL 가능"
        varchar run_state "RUNNING STOPPED, 기본 STOPPED"
    }
    AI_MODEL {
        bigint ai_model_id PK
        varchar model_name "model_name+version UNIQUE"
        varchar version
    }
    MART_SNAPSHOT {
        bigint snapshot_id PK
        timestamptz generated_at
        date period_start
        date period_end ">= period_start"
        int source_count ">= 0"
        text output_dir
        jsonb summary
    }
```

## DB 제약조건 (코드에 반영됨)
| 제약 | 테이블 | 내용 |
|---|---|---|
| CHECK | InspectionJob.status | PENDING / RUNNING / SUCCESS / FAILED |
| CHECK | InferenceEvent.decision, review_decision | OK / NG / UNKNOWN (review 는 NULL 허용) |
| UNIQUE | InferenceEvent.job_id | 요청당 결과 최대 1건, 재전송 중복 방지 |
| CHECK | DetectionResult | 0 ≤ x_min < x_max, 0 ≤ y_min < y_max, confidence 0~1 |
| CHECK | Device.run_state | RUNNING / STOPPED |
| UNIQUE | AIModel | (model_name, version) |
| CHECK | MartSnapshot | period_end ≥ period_start |
| INDEX | InferenceEvent.recorded_at, InspectionJob.finished_at | 날짜별 조회 · 작업 실패율 |

## 검증
`backend/inspections/tests.py` 가 STEP 05 샘플(J001 NG·플라스틱 2개 / J002 UNKNOWN / J003 FAILED)을 그대로 넣고
전체 2 · OK 0 · NG 1 · UNKNOWN 1 · 플라스틱 2개 · 작업 실패율 33.33% 와 위 제약조건을 확인한다.
