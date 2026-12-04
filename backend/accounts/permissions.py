"""근무자/관리자 구분 규칙 — 한 곳에서만 정의한다.

임시 기준: 관리자 = is_staff (팀 확정 전). 바뀌면 이 파일만 고친다.
"""


def is_admin(user) -> bool:
    return bool(user.is_authenticated and user.is_staff)
