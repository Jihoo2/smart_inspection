from django.contrib.auth import authenticate, login, logout
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from .permissions import is_admin

ERROR_MESSAGE = "아이디·비밀번호 또는 로그인 유형을 확인하세요."


@require_http_methods(["GET", "POST"])
def login_view(request):
    role = request.POST.get("role") or request.GET.get("role") or "worker"
    if request.method == "POST":
        user = authenticate(
            request,
            username=request.POST.get("username", ""),
            password=request.POST.get("password", ""),
        )
        want_admin = role == "admin"
        # 인증 실패 또는 선택한 탭과 계정 역할이 다르면 거부
        if user is None or is_admin(user) != want_admin:
            return render(request, "accounts/login.html", {"error": ERROR_MESSAGE, "role": role}, status=401)
        login(request, user)
        return redirect("dashboard:index" if want_admin else "inspections:worker")
    return render(request, "accounts/login.html", {"role": role})


@require_http_methods(["POST"])
def logout_view(request):
    logout(request)
    return redirect("accounts:login")
