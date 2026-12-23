from datetime import timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from social.api.couple_profile_serializers import StrictSerializer
from social.api.moment_views import PrivateResponseMixin
from social.api.plans import PlanThrottle
from social.models import CoupleQuestionDay, CoupleStatus
from social.services.moment_publication import current_couple
from social.services.plans import PlanConflict

STATUSES = ("Feeling cosy", "Thinking of you", "Could use a hug", "A little busy", "Miss you", "Happy", "Busy", "")


class StatusInput(StrictSerializer):
    couple = serializers.IntegerField(min_value=1)
    request_id = serializers.UUIDField()
    expected_revision = serializers.IntegerField(min_value=0)
    text = serializers.ChoiceField(choices=STATUSES, allow_blank=True)


def data(status):
    active = status.expires_at is not None and status.expires_at > timezone.now()
    return {"author": status.author_id, "text": status.text if active else "",
        "expires_at": status.expires_at if active else None, "revision": status.revision}


def annual_event(value, today):
    if not value or value.year >= today.year:
        return False
    # Celebrate February 29 on the last day of February in non-leap years.
    try:
        return value.replace(year=today.year) == today
    except ValueError:
        return value.replace(year=today.year, day=28) == today


def home_occasions(couple, members, viewer_id, now):
    """Return only today's flags to a current member, never DOBs or ages."""
    zone = CoupleQuestionDay.objects.filter(
        couple=couple, audience_membership_ids=[m.pk for m in members]
    ).values_list("time_zone", flat=True).first()
    try:
        today = now.astimezone(ZoneInfo(zone or "UTC")).date()
    except (ValueError, ZoneInfoNotFoundError):
        today = now.date()
    birthdays = dict(get_user_model().objects.filter(
        pk__in=[m.user_id for m in members]
    ).values_list("pk", "dob"))
    events = []
    for member in members:
        if annual_event(birthdays.get(member.user_id), today):
            events.append("mine_birthday" if member.user_id == viewer_id else "partner_birthday")
    if annual_event(couple.anniversary_date, today):
        events.append("anniversary")
    if (today.month, today.day) == (2, 14):
        events.append("valentine")
    return events


class CoupleStatusView(PrivateResponseMixin, viewsets.GenericViewSet):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [JSONParser]
    throttle_classes = [PlanThrottle]

    def list(self, request):
        couple_id = serializers.IntegerField(min_value=1).run_validation(request.query_params.get("couple"))
        couple, members = current_couple(request.user, couple_id)
        rows = CoupleStatus.objects.filter(couple=couple, audience_membership_ids=[m.pk for m in members])
        now = timezone.now()
        snapshot = {"couple": couple.pk, "items": [data(s) for s in rows], "server_time": now}
        if request.query_params.get("occasions") == "1":
            snapshot["occasions"] = home_occasions(couple, members, request.user.pk, now)
        return Response({"data": snapshot})

    @action(detail=False, methods=["put"], url_path="mine")
    def mine(self, request):
        value = StatusInput(data=request.data); value.is_valid(raise_exception=True)
        fields = value.validated_data
        with transaction.atomic():
            couple, members = current_couple(request.user, fields["couple"], lock=True)
            audience = [m.pk for m in members]
            status, _ = CoupleStatus.objects.get_or_create(couple=couple, author=request.user,
                defaults={"audience_membership_ids": audience})
            if status.audience_membership_ids != audience:
                status.audience_membership_ids = audience
                status.revision = 0
                status.request_id = None
            payload = {"text": fields["text"], "expected_revision": fields["expected_revision"]}
            if status.request_id == fields["request_id"]:
                if status.request_payload != payload:
                    raise PlanConflict("This request was used for another status.")
            else:
                if status.revision != fields["expected_revision"]:
                    raise PlanConflict("Your status changed. Refresh before saving.")
                changed = status.text != fields["text"]
                status.text = fields["text"]
                status.expires_at = timezone.now() + timedelta(hours=24) if status.text else None
                status.revision += 1
                status.request_id = fields["request_id"]
                status.request_payload = payload
                status.save()
                if changed and status.text:
                    from notifications.services import partner_event
                    partner_event("status.changed", request.user, couple, status.pk,
                        f"{status.pk}:{status.revision}", expires_at=status.expires_at)
        return Response({"data": data(status)})
