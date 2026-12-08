from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

from dashboard import views as dashboard_views
from inspections import views as inspection_views

urlpatterns = [
    # API (주소는 docs/00_API계약표.md 와 같게 유지)
    path("api/v1/conveyor/start/", inspection_views.conveyor_start, name="conveyor-start"),
    path("api/v1/conveyor/stop/", inspection_views.conveyor_stop, name="conveyor-stop"),
    path("api/v1/inspections/", inspection_views.inspection_list, name="inspection-list"),
    path("api/v1/inspections/latest/", inspection_views.latest_inspection, name="inspection-latest"),
    path("api/v1/inspections/<uuid:event_id>/review/", inspection_views.review_inspection, name="inspection-review"),
    path("api/v1/inspections/<uuid:job_id>/image/", inspection_views.inspection_image, name="inspection-image"),
    path("api/v1/stats/today/", dashboard_views.stats_today, name="stats-today"),
    path("api/v1/stats/daily/", dashboard_views.stats_daily, name="stats-daily"),
    path("api/v1/stats/defect-types/", dashboard_views.stats_defect_types, name="stats-defect-types"),
    # 화면
    path("", RedirectView.as_view(pattern_name="accounts:login", permanent=False)),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("inspection/", include("inspections.urls")),
    path("dashboard/", include("dashboard.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
