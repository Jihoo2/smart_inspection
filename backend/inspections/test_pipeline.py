"""검사 파이프라인 테스트 — FastAPI 없이 call_ai 를 가짜 응답으로 바꿔서 확인한다.

판정 규칙 4개 / 성공 저장 / 실패 기록 / 같은 작업 2번 실행 방지 / 타이머 건너뛰기 조건 / 시작·중지 API
"""
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings

from .ai_client import AIError
from .judge import judge
from .models import AIModel, Device, InferenceEvent, InspectionJob
from .tasks import conveyor_tick, run_inspection


def pred(detections=(), blur=150.0):
    return {"model_name": "kimchi-yolo", "version": "v1", "image_width": 640, "image_height": 480,
            "blur_score": blur, "detections": list(detections), "infer_ms": 20.0, "is_mock": False}


PLASTIC = {"defect_type": "plastic_stone_metal", "confidence": 0.87, "x_min": 10, "y_min": 10, "x_max": 60, "y_max": 50}
LEAF = {"defect_type": "leaf_paper", "confidence": 0.31, "x_min": 80, "y_min": 80, "x_max": 120, "y_max": 110}


class JudgeTests(TestCase):
    """rules-v0.2 규칙별 확인"""

    def test_sure_defect_is_ng(self):
        self.assertEqual(judge(pred([PLASTIC]))[:2], ("NG", ["plastic_stone_metal 0.87"]))

    def test_blurry_sure_defect_is_still_ng_with_blur_reason(self):
        self.assertEqual(judge(pred([PLASTIC], blur=62.4))[:2], ("NG", ["plastic_stone_metal 0.87", "blur 62.4 < 100"]))

    def test_blurry_without_defect_is_unknown(self):
        self.assertEqual(judge(pred(blur=62.4)), ("UNKNOWN", ["blur 62.4 < 100"], []))

    def test_ingredient_class_is_ignored(self):
        onion = dict(PLASTIC, defect_type="green_onion_pepper", confidence=0.95)
        self.assertEqual(judge(pred([onion])), ("OK", [], []))

    def test_browning_goes_to_visual_check(self):
        brown = dict(PLASTIC, defect_type="disease_browning", confidence=0.6)
        self.assertEqual(judge(pred([brown]))[:2], ("UNKNOWN", ["disease_browning 0.60 (visual check)"]))

    def test_unsure_defect_is_unknown(self):
        self.assertEqual(judge(pred([LEAF]))[0], "UNKNOWN")

    def test_nothing_is_ok(self):
        self.assertEqual(judge(pred()), ("OK", [], []))


class SavedBoxTests(TestCase):
    """판정 사유에 적힌 박스만 DetectionResult 로 저장되는지"""

    def setUp(self):
        self.user = User.objects.create_user("worker1", password="pw")

    def run_with(self, detections):
        job = InspectionJob.objects.create(user=self.user, image_ref="/data/x.jpg")
        with patch("inspections.tasks.call_ai", return_value=(pred(detections), 30)):
            run_inspection(str(job.job_id))
        job.refresh_from_db()
        return job.event

    def test_ok_saves_no_box(self):
        onion = dict(PLASTIC, defect_type="green_onion_pepper", confidence=0.95)
        event = self.run_with([onion])
        self.assertEqual((event.decision, event.detections.count()), ("OK", 0))

    def test_ng_saves_only_sure_foreign_boxes(self):
        weak_branch = dict(PLASTIC, defect_type="branch", confidence=0.46)
        onion = dict(PLASTIC, defect_type="green_onion_pepper", confidence=0.95)
        event = self.run_with([PLASTIC, weak_branch, onion])
        self.assertEqual(event.decision, "NG")
        self.assertEqual(list(event.detections.values_list("defect_type", flat=True)), ["plastic_stone_metal"])

    def test_unknown_saves_candidate_for_review(self):
        event = self.run_with([LEAF])
        self.assertEqual((event.decision, event.detections.count()), ("UNKNOWN", 1))


def box(name, conf):
    return {"defect_type": name, "confidence": conf, "x_min": 1, "y_min": 1, "x_max": 2, "y_max": 2}


# 지후님 08-1 측정값 (docs/08-1_result.tsv) — 파일, 흐림 점수, 검출, 기대 판정
MEASURED = [
    ("foreign_0", 204.9, [("plastic_stone_metal", .93), ("plastic_stone_metal", .89), ("leaf_paper", .56)], "NG"),
    ("foreign_0_blur15", 68.1, [("plastic_stone_metal", .92), ("plastic_stone_metal", .78)], "NG"),
    ("foreign_0_blur41", 11.3, [("plastic_stone_metal", .92), ("plastic_stone_metal", .49)], "NG"),
    ("foreign_1", 194.2, [("plastic_stone_metal", .94), ("plastic_stone_metal", .84)], "NG"),
    ("foreign_1_blur15", 62.7, [("plastic_stone_metal", .94)], "NG"),
    ("foreign_1_blur41", 10.3, [("plastic_stone_metal", .94)], "NG"),
    ("foreign_2", 208.5, [("branch", .95), ("branch", .46)], "NG"),
    ("foreign_2_blur15", 67.1, [("branch", .95), ("branch", .41)], "NG"),
    ("foreign_2_blur41", 10.8, [("branch", .95), ("branch", .75)], "NG"),
    ("normal", 179.1, [("green_onion_pepper", .95), ("green_onion_pepper", .40)], "OK"),
    ("normal_blur15", 57.0, [("green_onion_pepper", .94), ("green_onion_pepper", .50)], "UNKNOWN"),
    ("normal_blur41", 9.4, [("green_onion_pepper", .91), ("green_onion_pepper", .48)], "UNKNOWN"),
]


class MeasuredDataTests(TestCase):
    """08-1 측정 12건이 rules-v0.2 에서 기대대로 판정되는지"""

    def test_measured_images(self):
        for name, blur, dets, expected in MEASURED:
            with self.subTest(name):
                decision, _, _ = judge(pred([box(n, c) for n, c in dets], blur=blur))
                self.assertEqual(decision, expected)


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
        self.assertEqual(body["detections"][0]["defect_type"], "plastic_stone_metal")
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


class AiClientHeaderTests(TestCase):
    """call_ai 가 X-Job-Id 헤더를 FastAPI 로 보내는지"""

    def test_job_id_header_is_sent(self):
        import tempfile
        from unittest.mock import MagicMock

        from .ai_client import call_ai
        img = tempfile.NamedTemporaryFile(suffix=".jpg", delete=False)
        img.write(b"fake"); img.close()
        fake = MagicMock(status_code=200)
        fake.json.return_value = pred()
        with patch("inspections.ai_client.httpx.post", return_value=fake) as post:
            call_ai(img.name, job_id="abc-123")
        self.assertEqual(post.call_args.kwargs["headers"], {"X-Job-Id": "abc-123"})


class ReviewApiTests(TestCase):
    """재검토 대상 목록 · 재검토 저장"""

    def setUp(self):
        self.worker = User.objects.create_user("worker1", password="pw")
        self.admin = User.objects.create_user("admin1", password="pw", is_staff=True)
        self.events = {}
        for d in ["OK", "NG", "UNKNOWN"]:
            job = InspectionJob.objects.create(user=self.worker, image_ref="/data/x.jpg", status="SUCCESS")
            self.events[d] = InferenceEvent.objects.create(job=job, decision=d, rule_version="rules-v0.2")

    def url(self, d):
        return f"/api/v1/inspections/{self.events[d].event_id}/review/"

    def test_list_filters_unknown_not_reviewed(self):
        self.client.force_login(self.worker)
        body = self.client.get("/api/v1/inspections/?decision=UNKNOWN&reviewed=false").json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["results"][0]["decision"], "UNKNOWN")

    def test_admin_review_keeps_original_decision(self):
        self.client.force_login(self.admin)
        r = self.client.patch(self.url("UNKNOWN"), {"review_decision": "OK", "review_note": "양념"},
                              content_type="application/json")
        self.assertEqual(r.status_code, 200)
        ev = InferenceEvent.objects.get(pk=self.events["UNKNOWN"].pk)
        self.assertEqual((ev.decision, ev.review_decision, ev.reviewer), ("UNKNOWN", "OK", self.admin))
        body = self.client.get("/api/v1/inspections/?decision=UNKNOWN&reviewed=false").json()
        self.assertEqual(body["count"], 0)

    def test_worker_cannot_review(self):
        self.client.force_login(self.worker)
        r = self.client.patch(self.url("UNKNOWN"), {"review_decision": "OK"}, content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_second_review_is_409(self):
        self.client.force_login(self.admin)
        self.client.patch(self.url("UNKNOWN"), {"review_decision": "OK"}, content_type="application/json")
        r = self.client.patch(self.url("UNKNOWN"), {"review_decision": "NG"}, content_type="application/json")
        self.assertEqual(r.status_code, 409)

    def test_invalid_value_is_400(self):
        self.client.force_login(self.admin)
        r = self.client.patch(self.url("UNKNOWN"), {"review_decision": "UNKNOWN"}, content_type="application/json")
        self.assertEqual(r.status_code, 400)
