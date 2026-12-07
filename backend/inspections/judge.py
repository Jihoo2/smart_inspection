"""[파이프라인 ④] 판정 — FastAPI 예측값에 팀 규칙을 적용해 OK · NG · UNKNOWN 을 정한다.

입력: FastAPI 응답 dict (blur_score, detections)
출력: (decision, reasons)
기준값: settings.JUDGE — 값을 바꾸면 rule_version 도 올린다
DB 는 건드리지 않는다 (저장은 tasks.py)
"""
from django.conf import settings


def judge(prediction):
    """기능: 예측 결과 1건을 판정한다. 위에서부터 순서대로 확인하고 먼저 걸린 규칙으로 결정."""
    rule = settings.JUDGE
    blur = prediction.get("blur_score")
    detections = prediction.get("detections", [])

    # 규칙 1. 사진이 흐리면 AI 결과를 믿을 수 없다 → 사람이 본다
    if blur is not None and blur < rule["blur_min"]:
        return "UNKNOWN", [f"blur {blur:.1f} < {rule['blur_min']:.0f}"]

    # 규칙 2. 확실한 이물이 하나라도 있으면 불량
    sure = [d for d in detections if (d.get("confidence") or 0) >= rule["ng_conf"]]
    if sure:
        return "NG", [f"{d['defect_type']} {d['confidence']:.2f}" for d in sure]

    # 규칙 3. 애매한 이물만 있으면 사람이 본다
    unsure = [d for d in detections if (d.get("confidence") or 0) >= rule["review_conf"]]
    if unsure:
        return "UNKNOWN", [f"{d['defect_type']} {d['confidence']:.2f} (review)" for d in unsure]

    # 규칙 4. 해당 없음 → 정상
    return "OK", []
