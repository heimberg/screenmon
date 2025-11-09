from __future__ import annotations

from datetime import timedelta

from django import forms
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import SessionCode


class SessionCodeForm(forms.ModelForm):
    duration_days = forms.IntegerField(
        min_value=0,
        initial=0,
        label=_("Days"),
        widget=forms.NumberInput(attrs={"placeholder": "0"}),
    )
    duration_hours = forms.IntegerField(
        min_value=0,
        initial=0,
        label=_("Hours"),
        widget=forms.NumberInput(attrs={"placeholder": "0"}),
    )
    duration_minutes = forms.IntegerField(
        min_value=0,
        initial=0,
        label=_("Minutes"),
        widget=forms.NumberInput(attrs={"placeholder": "0"}),
    )
    max_candidates = forms.IntegerField(
        required=False,
        min_value=0,
        label=_("Max candidates"),
        help_text=_("Optional cap; leave blank for unlimited."),
        widget=forms.NumberInput(attrs={"placeholder": "e.g., 30"}),
    )

    class Meta:
        model = SessionCode
        fields = ["exam_name", "max_candidates"]
        widgets = {"exam_name": forms.TextInput(attrs={"placeholder": _("Exam title")})}
        labels = {"exam_name": _("Exam name")}

    def clean(self):
        cleaned = super().clean()
        days = cleaned.get("duration_days") or 0
        hours = cleaned.get("duration_hours") or 0
        minutes = cleaned.get("duration_minutes") or 0
        total_minutes = (days * 24 * 60) + (hours * 60) + minutes
        if total_minutes <= 0:
            raise forms.ValidationError(_("Duration must be greater than zero."))
        max_window = timezone.now() + timedelta(days=7)
        expires_at = timezone.now() + timedelta(minutes=total_minutes)
        if expires_at > max_window:
            raise forms.ValidationError(_("Expiration cannot exceed seven days from now."))
        cleaned["expires_at_derived"] = expires_at
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        expires_at = self.cleaned_data.get("expires_at_derived") or timezone.now()
        instance.expires_at = expires_at
        if commit:
            instance.save()
        return instance
