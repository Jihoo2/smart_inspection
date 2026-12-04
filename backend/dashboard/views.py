from django.contrib.auth.decorators import login_required, user_passes_test
from django.shortcuts import render

from accounts.permissions import is_admin


@login_required
@user_passes_test(is_admin)
def index(request):
    """관리자 통계 대시보드. 데이터 연결은 STEP 09에서."""
    return render(request, "dashboard/index.html")
