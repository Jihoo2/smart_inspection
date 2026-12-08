import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(key, default=None):
    return os.environ.get(key, default)


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-change-me")
DEBUG = env("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "accounts",
    "inspections",
    "dashboard",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "smart_inspection"),
        "USER": env("POSTGRES_USER", "smart"),
        "PASSWORD": env("POSTGRES_PASSWORD", "smart"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 시간: DB에는 UTC, 화면·집계는 한국시간
LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

LOGIN_URL = "accounts:login"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}

# Celery
CELERY_BROKER_URL = env("REDIS_URL", "redis://localhost:6379/0")
CELERY_TASK_ACKS_LATE = True              # 작업이 끝난 뒤 완료 신호 → Worker가 죽으면 재전달
CELERY_WORKER_PREFETCH_MULTIPLIER = 1     # 한 번에 하나씩 가져감
CELERY_TIMEZONE = TIME_ZONE
CONVEYOR_TICK_SEC = int(env("CONVEYOR_TICK_SEC", "60"))
CELERY_BEAT_SCHEDULE = {
    # 주기마다 운전 상태를 확인하고, RUNNING 이면 검사 1건 실행
    "conveyor-tick": {"task": "inspections.tasks.conveyor_tick", "schedule": CONVEYOR_TICK_SEC},
}

# AI 서버
AI_SERVICE_URL = env("AI_SERVICE_URL", "http://localhost:8001")
AI_TIMEOUT_SEC = float(env("AI_TIMEOUT_SEC", "10"))

# 모의 컨베이어 이미지 폴더 (docker: ./data 를 /data 로 연결)
CONVEYOR_IMAGE_DIR = Path(env("CONVEYOR_IMAGE_DIR", "/data/conveyor_images"))

# Data Mart 파일 저장 위치 (Raw · Staging · Mart). Git 에 올리지 않는다 (.gitignore: data/lakehouse/)
LAKEHOUSE_DIR = Path(env("LAKEHOUSE_DIR", "/data/lakehouse"))

# 판정 기준 — 값을 바꾸면 rule_version 도 올린다 (근거: docs/08-1_result.tsv, docs/12_기능카드.md)
JUDGE = {
    "rule_version": "rules-v0.2",
    "ng_conf": 0.50,        # 이 이상이면 확실한 이물
    "review_conf": 0.25,    # 이 이상 ~ ng_conf 미만이면 애매한 이물
    "blur_min": 100.0,      # 이 미만이면 흐린 사진 (임시값, 실제 카메라로 다시 측정)
    # 이물로 셀 클래스 (모델 클래스 0~3). green_onion_pepper(재료) · rubber_glove_unused(미사용)는 무시
    "ng_classes": ["leaf_paper", "plastic_stone_metal", "branch", "insect"],
    # 사람이 확인할 클래스 (교과 8: 갈변은 Recall 0 → 육안 검사). 끄려면 [] 로
    "review_classes": ["disease_browning"],
}
