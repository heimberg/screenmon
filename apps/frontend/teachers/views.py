from __future__ import annotations

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.translation import gettext as _

from .forms import SessionCodeForm
from .models import Capture, SessionCode, SessionInsight, Student


class TeacherLoginView(LoginView):
    template_name = "teachers/login.html"


class TeacherLogoutView(LogoutView):
    next_page = reverse_lazy("teachers:login")


@login_required
def dashboard(request: HttpRequest) -> HttpResponse:
    form = SessionCodeForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        session_code = form.save(commit=False)
        session_code.created_by = request.user
        session_code.save()
        messages.success(
            request,
            _("Session code %(code)s created for %(exam)s.")
            % {"code": session_code.code, "exam": session_code.exam_name},
        )
        return redirect("teachers:dashboard")

    active_codes = SessionCode.objects.filter(created_by=request.user)
    return render(
        request,
        "teachers/dashboard.html",
        {
            "form": form,
            "active_codes": active_codes,
            "retention_days": settings.DATA_RETENTION_DAYS,
        },
    )


@login_required
def revoke_session(request: HttpRequest, pk: int) -> HttpResponse:
    session = get_object_or_404(SessionCode, pk=pk, created_by=request.user)
    if request.method == "POST":
        session.revoke()
        messages.info(
            request,
            _("Session code %(code)s revoked.") % {"code": session.code},
        )
    return redirect("teachers:dashboard")


@login_required
def session_detail(request: HttpRequest, pk: int) -> HttpResponse:
    session = get_object_or_404(SessionCode, pk=pk, created_by=request.user)
    capture_qs = (
        Capture.objects.filter(session=session)
        .select_related("student")
        .order_by("student__display_name", "-captured_at")
    )

    grouped_map: dict[Student, list[Capture]] = {}
    for capture in capture_qs:
        grouped_map.setdefault(capture.student, []).append(capture)

    student_ids = [student.id for student in grouped_map.keys()]
    insights = {
        insight.student_id: insight
        for insight in SessionInsight.objects.filter(session=session, student_id__in=student_ids)
    }
    grouped = [
        (student, grouped_map[student], insights.get(student.id))
        for student in grouped_map.keys()
    ]

    return render(
        request,
        "teachers/session_detail.html",
        {
            "session": session,
            "grouped_captures": grouped,
            "total_captures": capture_qs.count(),
        },
    )
