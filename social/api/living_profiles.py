"""Private, self-addressed profile. This projection is never used for discovery."""
from datetime import timedelta
from uuid import uuid4

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response

from authentication.models import UserModel
from social.api.couple_profile_serializers import StrictSerializer
from social.api.couple_profile_views import ProfileAPI, photo_response
from social.models import CoupleMembershipModel, PersonalPage, SharedPage
from social.services.couple_profile_sections import ProfileConflict, profile_data, profile_for, interests_for


class Detail(StrictSerializer):
    key = serializers.ChoiceField(choices=("usual", "comfort", "joy", "birthday"))
    text = serializers.CharField(max_length=160, allow_blank=True)
    share = serializers.BooleanField()


class Note(StrictSerializer):
    text = serializers.CharField(max_length=125, allow_blank=True)
    duration = serializers.ChoiceField(choices=("tonight", "today", "week"))


class Letter(StrictSerializer):
    text = serializers.CharField(max_length=240, allow_blank=True)


class Phrase(StrictSerializer):
    title = serializers.CharField(max_length=45)
    meaning = serializers.CharField(max_length=110)
    origin = serializers.CharField(max_length=200)
    art = serializers.IntegerField(min_value=0, max_value=2)


class Remove(StrictSerializer):
    id = serializers.UUIDField()


class Picks(StrictSerializer):
    picks = serializers.ListField(child=serializers.ChoiceField(
        choices=("pottery", "bus", "momos", "sunrise")), min_length=1, max_length=2)

    def validate_picks(self, value):
        if len(value) != len(set(value)):
            raise serializers.ValidationError("Choose distinct ideas.")
        return value


ACTIONS = dict(detail=Detail, note=Note, letter=Letter, hide=Remove, phrase=Phrase,
               remove=Remove, seal=Picks, withdraw=StrictSerializer, restart=StrictSerializer)


class Edit(StrictSerializer):
    action = serializers.ChoiceField(choices=tuple(ACTIONS))
    values = serializers.DictField()
    revision = serializers.IntegerField(min_value=0)
    audience = serializers.CharField(max_length=64, allow_blank=True)
    round_id = serializers.IntegerField(min_value=0)


def context(user, write=False):
    member = CoupleMembershipModel.objects.filter(user=user, ended_at__isnull=True).first()
    if not member:
        if write:
            UserModel.objects.select_for_update().get(pk=user.pk)
            if CoupleMembershipModel.objects.filter(user=user, ended_at__isnull=True).exists():
                raise ProfileConflict()
        return None, [], "", None
    couple, members, _ = profile_for(user, member.couple_id, owner=True, lock=write)
    if len(members) != 2:
        raise ProfileConflict()
    a, b = sorted(m.pk for m in members)
    page = SharedPage.objects.filter(first_id=a, second_id=b).first()
    return couple, members, f"{a}:{b}", page or SharedPage(first_id=a, second_id=b)


def personal(page, audience, owner):
    details = {}
    for key, item in page.details.items():
        visible = bool(audience and item["audience"] == audience)
        if owner or visible:
            details[key] = {"text": item["text"], "shared": visible}
    result = {"details": details}
    if (page.note and page.audience == audience and (audience or owner)
            and page.expires and page.expires > timezone.now()):
        result.update(note=page.note, duration=page.duration, expires=page.expires)
    return result


def snapshot(request, ctx, mine):
    couple, members, audience, page = ctx
    user = request.user
    data = dict(account=user.pk, audience=audience, revision=mine.revision,
                me=personal(mine, audience, True), round_id=0,
                name=user.full_name or user.username or "", username=user.username or "",
                interests=interests_for(user), bio=user.bio or "", find_details=user.share_partner_details,
                portrait=request.build_absolute_uri(user.profile_photo.url) if user.profile_photo else None)
    # Album entries are self-only. Never include storage URLs in this response.
    data["album"] = [request.build_absolute_uri(f"/api/social/profiles/living/photos/{pk}/")
                     for pk in user.user_photos.filter(removed=False).exclude(photo="").exclude(
                         photo__isnull=True).values_list("pk", flat=True)[:10]]
    if page:
        other = next(m.user for m in members if m.user_id != user.pk)
        theirs = PersonalPage.objects.filter(user=other).first() or PersonalPage()
        letter = page.letters.get(str(other.pk), {})
        data.update(couple=profile_data(request, couple, members, True),
                    room=couple.chat_rooms.values_list("pk", flat=True).first(),
                    partner=personal(theirs, audience, False), partner_bio=other.bio or "",
                    partner_handle=other.username or "", round_id=page.round_id,
                    phrases=page.phrases, sent=page.letters.get(str(user.pk), {}).get("text", ""),
                    sealed=str(user.pk) in page.ballots, resolved=page.matches is not None,
                    matches=page.matches or [])
        if letter and not letter.get("hidden"):
            data["received"] = letter
    return Response({"data": data})


def change(user, mine, ctx, command, v):
    _, members, audience, page = ctx
    action = command["action"]
    if mine.revision != command["revision"] or audience != command["audience"]:
        raise ProfileConflict()
    uid = str(user.pk)
    if action == "detail":
        if v["share"] and not audience:
            raise ProfileConflict()
        if v["text"]:
            mine.details[v["key"]] = dict(text=v["text"], audience=audience if v["share"] else "")
        else:
            mine.details.pop(v["key"], None)
    elif action == "note":
        mine.note, mine.duration, mine.audience = v["text"], v["duration"], audience
        # Relative lifetimes are independent of phone and server time zones.
        hours = {"tonight": 12, "today": 24, "week": 168}[mine.duration]
        mine.expires = timezone.now() + timedelta(hours=hours) if mine.note else None
    elif not page:
        raise ProfileConflict()
    elif action == "letter":
        if v["text"]:
            page.letters[uid] = dict(id=str(uuid4()), text=v["text"])
        else:
            page.letters.pop(uid, None)
    elif action == "hide":
        key = str(next(m.user_id for m in members if m.user_id != user.pk))
        if page.letters.get(key, {}).get("id") != str(v["id"]):
            raise ProfileConflict()
        page.letters[key]["hidden"] = True
    elif action == "phrase":
        if len(page.phrases) >= 100:
            raise serializers.ValidationError("Remove an entry before adding another.")
        page.phrases.insert(0, dict(v, id=str(uuid4()), author=user.pk))
    elif action == "remove":
        rows = [p for p in page.phrases if p["id"] != str(v["id"]) or p["author"] != user.pk]
        if len(rows) == len(page.phrases):
            raise ProfileConflict()
        page.phrases = rows
    elif command["round_id"] != page.round_id:
        raise ProfileConflict()
    elif action == "restart":
        if page.matches is None:
            raise ProfileConflict()
        page.matches = None
        page.round_id += 1
    elif action == "withdraw":
        if not page.ballots.pop(uid, None):
            raise ProfileConflict()
    elif action == "seal":
        if page.matches is not None or uid in page.ballots:
            raise ProfileConflict()
        page.ballots[uid] = v["picks"]
        if len(page.ballots) == 2:
            left, right = page.ballots.values()
            page.matches = sorted(set(left).intersection(right))
            page.ballots.clear()
    if page and action not in ("detail", "note"):
        page.save()
    mine.revision += 1
    mine.save()


class OwnPhoto(ProfileAPI):
    def get(self, request, photo_id):
        photo = get_object_or_404(request.user.user_photos, pk=photo_id, removed=False)
        return photo_response(photo.photo)


class LivingProfile(ProfileAPI):
    def get(self, request):
        ctx = context(request.user)
        mine = PersonalPage.objects.filter(user=request.user).first() or PersonalPage()
        return snapshot(request, ctx, mine)

    @transaction.atomic
    def patch(self, request):
        if not isinstance(request.data, dict):
            raise serializers.ValidationError("Expected a profile action.")
        command = Edit(data=request.data)
        command.is_valid(raise_exception=True)
        args = command.validated_data
        values = ACTIONS[args["action"]](data=args["values"])
        values.is_valid(raise_exception=True)
        ctx = context(request.user, write=True)
        mine, _ = PersonalPage.objects.get_or_create(user=request.user)
        change(request.user, mine, ctx, args, values.validated_data)
        return snapshot(request, ctx, mine)
