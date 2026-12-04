from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def worker_view(request):
    """근무자 화면 — 컨베이어 자동검사. 데이터 연결은 STEP 08에서."""
    return render(request, "inspections/worker.html")
