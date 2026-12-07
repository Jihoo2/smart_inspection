"""검사 파이프라인 테스트 — FastAPI 없이 call_ai 를 가짜 응답으로 바꿔서 확인한다.

판정 규칙 4개 / 성공 저장 / 실패 기록 / 같은 작업 2번 실행 방지 / 타이머 건너뛰기 조건 / 시작·중지 API
"""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from .ai_client import AIError
from .judge import judge
from .models import AIModel, Device, InspectionJob
from .tasks import conveyor_tick, run_inspection


def pred(detections=(), blur=150.0):
    return {"model_name": "kimchi-yolo", "version": "v1", "image_width": 640, "image_height": 480,
            "blur_score": blur, "detections": list(detections), "infer_ms": 20.0, "is_mock": False}


PLASTIC = {"defect_type": "plastic", "confidence": 0.87, "x_min": 10, "y_min": 10, "x_max": 60, "y_max": 50}
LEAF = {"defect_type": "leaf", "confidence": 0.31, "x_min": 80, "y_min": 80, "x_max": 120, "y_max": 110}


class JudgeTests(TestCase):
    def test_blur_is_unknown(self):
        self.assertEqual(judge(pred([PLASTIC], blur=62.4))[0], "UNKNOWN")

    def test_sure_defect_is_ng(self):
        self.assertEqual(judge(pred([PLASTIC])), ("NG", ["plastic 0.87"]))

    def test_unsure_defect_is_unknown(self):
        self.assertEqual(judge(pred([LEAF]))[0], "UNKNOWN")

    def test_nothing_is_ok(self):
        self.assertEqual(judge(pred()), ("OK", []))


class RunInspectionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("worker1", password="pw")
        self.job = InspectionJob.objects.create(user=self.user, image_ref="/data/x.jpg")

    @patch("inspections.tasks.call_ai", return_value=(pred([PLASTIC]), 35))
    def test_success_saves_event_and_detection(self, _):
        self.assertEqual(run_inspection(str(self.job.job_id)), "SUCCESS NG")
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, "SUCCESS")
        self.assertEqual(self.job.ai_http_ms, 35)
        self.assertEqual(self.job.event.detections.count(), 1)
        self.assertEqual(AIModel.objects.count(), 1)

    @patch("inspections.tasks.call_ai", side_effect=AIError("ai_unreachable"))
    def test_ai_failure_is_recorded(self, _):
        run_inspection(str(self.job.job_id))
        self.job.refresh_from_db()
        self.assertEqual((self.job.status, self.job.failure_reason), ("FAILED", "ai_unreachable"))
        self.assertFalse(hasattr(self.job, "event"))

    @patch("inspections.tasks.call_ai", return_value=(pred([dict(PLASTIC, x_max=999)]), 30))
    def test_box_outside_image_fails(self, _):
        run_inspection(str(self.job.job_id))
        self.job.refresh_from_db()
        self.assertEqual(self.job.failure_reason, "invalid_bbox")

    @patch("inspections.tasks.call_ai", return_value=(pred(), 30))
    def test_same_job_runs_once(self, mock_ai):
        run_inspection(str(self.job.job_id))
        self.assertEqual(run_inspection(str(self.job.job_id)), "skip: not pending")
        self.assertEqual(mock_ai.call_count, 1)


class TickTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("worker1", password="pw")
        self.device = Device.objects.create(pk=1, device_name="모의 컨베이어", device_type="mock_conveyor")

    def test_stopped_device_skips(self):
        self.assertEqual(conveyor_tick(), "skip: stopped")

    def test_busy_skips(self):
        Device.objects.filter(pk=1).update(run_state="RUNNING", run_started_by=self.user)
        InspectionJob.objects.create(user=self.user, image_ref="a.jpg", status="RUNNING")
        self.assertEqual(conveyor_tick(), "skip: busy")

    @patch("inspections.tasks.call_ai", return_value=(pred(), 30))
    @patch("inspections.tasks.pick_next_image", return_value="/data/conveyor_images/001.jpg")
    def test_running_device_creates_job_as_starter(self, *_):
        Device.objects.filter(pk=1).update(run_state="RUNNING", run_started_by=self.user)
        self.assertEqual(conveyor_tick(), "SUCCESS OK")
        job = InspectionJob.objects.get()
        self.assertEqual((job.user, job.event.device_id), (self.user, 1))


class ConveyorApiTests(TestCase):
    def test_start_records_starter_and_stop(self):
        user = User.objects.create_user("worker1", password="pw")
        self.client.force_login(user)
        r = self.client.post("/api/v1/conveyor/start/")
        self.assertEqual(r.json()["run_state"], "RUNNING")
        self.assertEqual(Device.objects.get(pk=1).run_started_by, user)
        r = self.client.post("/api/v1/conveyor/stop/")
        self.assertEqual(r.json()["run_state"], "STOPPED")

    def test_login_required(self):
        self.assertEqual(self.client.post("/api/v1/conveyor/start/").status_code, 403)


class LatestApiTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("worker1", password="pw")
        self.client.force_login(self.user)

    def test_no_record_is_404(self):
        self.assertEqual(self.client.get("/api/v1/inspections/latest/").status_code, 404)

    @patch("inspections.tasks.call_ai", return_value=(pred([PLASTIC]), 35))
    def test_latest_returns_result(self, _):
        job = InspectionJob.objects.create(user=self.user, image_ref="/data/x.jpg")
        run_inspection(str(job.job_id))
        body = self.client.get("/api/v1/inspections/latest/").json()
        self.assertEqual((body["status"], body["decision"]), ("SUCCESS", "NG"))
        self.assertEqual(body["detections"][0]["defect_type"], "plastic")
        self.assertEqual(body["image_url"], f"/api/v1/inspections/{job.job_id}/image/")

    @patch("inspections.tasks.call_ai", side_effect=AIError("model_not_ready"))
    def test_failed_has_no_decision(self, _):
        job = InspectionJob.objects.create(user=self.user, image_ref="/data/x.jpg")
        run_inspection(str(job.job_id))
        body = self.client.get("/api/v1/inspections/latest/").json()
        self.assertEqual((body["status"], body["decision"], body["failure_reason"]), ("FAILED", None, "model_not_ready"))


class ImageApiTests(TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "conveyor_images").mkdir()
        self.img = self.tmp / "conveyor_images" / "a.png"
        self.img.write_bytes(b"\x89PNG fake")
        self.user = User.objects.create_user("worker1", password="pw")
        self.client.force_login(self.user)

    def test_image_is_served(self):
        job = InspectionJob.objects.create(user=self.user, image_ref=str(self.img))
        with override_settings(CONVEYOR_IMAGE_DIR=self.tmp / "conveyor_images"):
            r = self.client.get(f"/api/v1/inspections/{job.job_id}/image/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"\x89PNG fake")

    def test_outside_data_folder_is_blocked(self):
        job = InspectionJob.objects.create(user=self.user, image_ref="/etc/passwd")
        with override_settings(CONVEYOR_IMAGE_DIR=self.tmp / "conveyor_images"):
            self.assertEqual(self.client.get(f"/api/v1/inspections/{job.job_id}/image/").status_code, 404)
