"""[파이프라인 ①] 응답 모양 — DB 행을 화면이 받을 JSON 으로 바꾼다.

필드 이름은 docs/00_API계약표.md 와 같게 유지한다.
"""
from rest_framework import serializers

from .models import DetectionResult


class DetectionSerializer(serializers.ModelSerializer):
    """이물 박스 1개 → {"defect_type", "confidence", "x_min", "y_min", "x_max", "y_max"}"""

    class Meta:
        model = DetectionResult
        fields = ["defect_type", "confidence", "x_min", "y_min", "x_max", "y_max"]
