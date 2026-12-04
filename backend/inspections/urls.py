from django.urls import path

from . import views

app_name = "inspections"
urlpatterns = [
    path("", views.worker_view, name="worker"),
]
