from __future__ import annotations

from django.urls import path

from .views import TeacherLoginView, TeacherLogoutView, dashboard, revoke_session, session_detail

app_name = "teachers"

urlpatterns = [
    path("login/", TeacherLoginView.as_view(), name="login"),
    path("logout/", TeacherLogoutView.as_view(), name="logout"),
    path("", dashboard, name="dashboard"),
    path("sessions/<int:pk>/revoke/", revoke_session, name="revoke-session"),
    path("sessions/<int:pk>/", session_detail, name="session-detail"),
]
