from django.test import SimpleTestCase

from .kpi import defect_rate, fail_rate, unknown_rate


class KpiTests(SimpleTestCase):
    """docs/05_KPI정의서 예시값과 같은지 확인"""

    def test_defect_rate_example(self):
        self.assertEqual(defect_rate(ok=112, ng=6), 5.08)

    def test_unknown_rate_example(self):
        self.assertEqual(unknown_rate(ok=112, ng=6, unknown=2), 1.67)

    def test_fail_rate_example(self):
        # 요청 10건: 성공 7, 실패 1, 진행 중 2 → 12.5%
        self.assertEqual(fail_rate(success=7, failed=1), 12.5)

    def test_zero_denominator_is_na(self):
        # 오늘 결과가 전부 UNKNOWN → 불량 판정률 N/A
        self.assertIsNone(defect_rate(ok=0, ng=0))
