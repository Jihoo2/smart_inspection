from django.contrib import admin

from .models import MartSnapshot


@admin.register(MartSnapshot)
class MartSnapshotAdmin(admin.ModelAdmin):
    list_display = ("snapshot_id", "generated_at", "period_start", "period_end", "source_count")
