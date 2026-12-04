"""KPI 계산 공통 함수 — 계산식은 docs/05_KPI정의서.md 기준.

분모가 0이면 0%가 아니라 None을 돌려주고, 화면에서 'N/A'로 표시한다.
"""


def rate(numerator: int, denominator: int):
    if denominator == 0:
        return None
    return round(numerator / denominator * 100, 2)


def defect_rate(ok: int, ng: int):
    """불량 판정률 = NG ÷ (OK + NG) × 100"""
    return rate(ng, ok + ng)


def unknown_rate(ok: int, ng: int, unknown: int):
    """판정 불가율 = UNKNOWN ÷ 전체 × 100"""
    return rate(unknown, ok + ng + unknown)


def fail_rate(success: int, failed: int):
    """작업 실패율 = FAILED ÷ (SUCCESS + FAILED) × 100 — 진행 중 요청은 분모에서 제외"""
    return rate(failed, success + failed)
