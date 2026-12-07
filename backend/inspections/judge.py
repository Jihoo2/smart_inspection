"""[파이프라인 ④] 판정 — FastAPI 예측값에 팀 규칙을 적용해 OK · NG · UNKNOWN 을 정한다.

입력: FastAPI 응답 dict (blur_score, detections)
출력: (decision, reasons, boxes)
  - boxes = 판정 근거가 된 박스만. DetectionResult 에는 이 박스만 저장한다
    (사유에 적힌 박스 = 저장된 박스. 파·고추, 근거가 아닌 후보는 저장하지 않음)
기준값: settings.JUDGE — 값을 바꾸면 rule_version 도 올린다
DB 는 건드리지 않는다 (저장은 tasks.py)

rules-v0.2 순서 (근거: 08-1 측정 — 흐림은 이물을 '놓치게' 하지만 '없는 이물을 만들지'는 않았다)
  1. 확실한 이물 → NG (흐려도 NG, 흐리면 사유에 함께 남김)
  2. 흐린 사진 → UNKNOWN (못 보고 지나간 이물이 있을 수 있음)
  3. 사람이 확인할 클래스(갈변) → UNKNOWN
  4. 애매한 이물 → UNKNOWN
  5. 해당 없음 → OK
흐린 사진은 어느 경우에도 OK 가 되지 않는다.
"""
from django.conf import settings


def judge(prediction):
    """기능: 예측 결과 1건을 판정한다. 위에서부터 순서대로 확인하고 먼저 걸린 규칙으로 결정."""
    rule = settings.JUDGE
    blur = prediction.get("blur_score")
    detections = prediction.get("detections", [])
    is_blurry = blur is not None and blur < rule["blur_min"]
    blur_reason = f"blur {blur:.1f} < {rule['blur_min']:.0f}" if is_blurry else None

    # 이물 클래스만 골라 둔다 (파·고추 같은 재료 클래스는 여기서 빠짐)
    foreign = [d for d in detections if d["defect_type"] in rule["ng_classes"]]

    # 규칙 1. 확실한 이물이 하나라도 있으면 불량 (흐려도 NG)
    sure = [d for d in foreign if (d.get("confidence") or 0) >= rule["ng_conf"]]
    if sure:
        reasons = [f"{d['defect_type']} {d['confidence']:.2f}" for d in sure]
        if is_blurry:
            reasons.append(blur_reason)     # 이력에서 '흐린 사진으로 내린 판정'인지 구분
        return "NG", reasons, sure

    # 규칙 2. 사진이 흐리면 못 본 이물이 있을 수 있다 → 사람이 본다 (근거 박스 없음)
    if is_blurry:
        return "UNKNOWN", [blur_reason], []

    # 규칙 3. 사람이 확인하기로 한 클래스(갈변)가 확실하게 보이면 → 사람이 본다
    review = [d for d in detections
              if d["defect_type"] in rule["review_classes"] and (d.get("confidence") or 0) >= rule["ng_conf"]]
    if review:
        return "UNKNOWN", [f"{d['defect_type']} {d['confidence']:.2f} (visual check)" for d in review], review

    # 규칙 4. 애매한 이물만 있으면 → 사람이 본다 (재판정할 위치를 알 수 있게 박스 저장)
    unsure = [d for d in foreign if (d.get("confidence") or 0) >= rule["review_conf"]]
    if unsure:
        return "UNKNOWN", [f"{d['defect_type']} {d['confidence']:.2f} (review)" for d in unsure], unsure

    # 규칙 5. 해당 없음 → 정상 (저장할 박스 없음)
    return "OK", [], []
