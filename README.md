# smart_inspection — 스마트 제조 AI 검사 시스템 (G5)

모의 컨베이어 이미지 → YOLO 이물 검출 → OK / NG / UNKNOWN 판정 → 근무자 화면·관리자 통계

## 폴더
| 폴더 | 역할 | 담당 |
|---|---|---|
| docs/ | 설계 문서 (DB 설계 기준선) | 전원 |
| backend/config | Django 설정, Celery 설정 | 공통 |
| backend/accounts | 로그인 (근무자/관리자) | 공통 |
| backend/inspections | 검사 요청·결과 저장, 근무자 화면, Celery 작업 | 운영 DB 쪽 |
| backend/dashboard | 관리자 통계, Data Mart, 운영 상태 | 분석 쪽 |
| ai_service/ | FastAPI YOLO 추론 (예측만, DB 접근 없음) | AI |
| data/conveyor_images | 모의 컨베이어가 고르는 이미지 | |
| data/test_images | AI 단독 검증용 6종 입력 | |

## 실행
```bash
cp .env.example .env
docker compose up --build
# 브라우저: http://localhost:8000   AI 서버 문서: http://localhost:8001/docs
docker compose exec django python manage.py createsuperuser
```

## 규칙 (바꾸지 않는 것)
- 업무 DB 저장은 Django/Celery만, FastAPI는 예측만 반환
- OK/NG/UNKNOWN 판정은 한 곳(inspections/judge.py, STEP 06 이후 작성)에서만
- 시간은 UTC 저장, 화면·집계는 Asia/Seoul
- 모델 파일(.pt), 이미지, .env는 Git에 올리지 않음
- 다른 사람 담당 파일·API 필드명을 바꿀 때는 먼저 합의
