from django.contrib import admin

from .models import AIModel, DetectionResult, Device, InferenceEvent, InspectionJob


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("device_id", "device_name", "device_type", "run_state", "last_seen_at")


@admin.register(AIModel)
class AIModelAdmin(admin.ModelAdmin):
    list_display = ("ai_model_id", "model_name", "version")


@admin.register(InspectionJob)
class InspectionJobAdmin(admin.ModelAdmin):
    list_display = ("job_id", "user", "status", "requested_at", "finished_at", "ai_http_ms")
    list_filter = ("status",)


class DetectionInline(admin.TabularInline):
    model = DetectionResult
    extra = 0


@admin.register(InferenceEvent)
class InferenceEventAdmin(admin.ModelAdmin):
    list_display = ("event_id", "job", "decision", "review_decision", "rule_version", "recorded_at")
    list_filter = ("decision", "review_decision")
    inlines = [DetectionInline]
