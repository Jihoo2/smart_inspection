"""개발용 수동 검사 1회 — Celery · 화면 없이 파이프라인만 확인한다.

사용: python manage.py inspect_once --user admin [--image /data/test_images/ng.jpg]
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from inspections.models import InspectionJob
from inspections.tasks import pick_next_image, run_inspection


class Command(BaseCommand):
    help = "이미지 1장으로 검사 파이프라인을 1회 실행하고 결과를 출력한다"

    def add_arguments(self, parser):
        parser.add_argument("--user", required=True, help="요청자 username")
        parser.add_argument("--image", help="이미지 경로 (생략하면 컨베이어 폴더에서 다음 이미지)")

    def handle(self, *args, **opts):
        # ① 요청자 확인
        user = get_user_model().objects.filter(username=opts["user"]).first()
        if user is None:
            raise CommandError(f"사용자 없음: {opts['user']}")
        # ② 이미지 정하기
        image = opts["image"] or pick_next_image()
        if image is None:
            raise CommandError("이미지가 없습니다 (--image 로 지정하거나 data/conveyor_images 에 넣기)")
        # ③ 검사 요청 생성 → 자동 운전과 같은 함수로 실행
        job = InspectionJob.objects.create(user=user, image_ref=str(image))
        result = run_inspection(str(job.job_id))
        # ④ 결과 출력
        job.refresh_from_db()
        self.stdout.write(f"job_id={job.job_id} image={job.image_ref}")
        self.stdout.write(f"결과: {result} (ai_http_ms={job.ai_http_ms}, failure_reason={job.failure_reason})")
        if hasattr(job, "event"):
            ev = job.event
            self.stdout.write(f"reasons={ev.reasons} rule={ev.rule_version} model={ev.ai_model}")
            for d in ev.detections.all():
                self.stdout.write(f"  - {d}  conf={d.confidence}")
