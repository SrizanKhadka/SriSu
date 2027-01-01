from social.api.living_profiles import LivingProfile, OwnPhoto

from django.contrib import admin
from django.urls import path, include, re_path
from social.api.retired import RetiredDatingView
from rest_framework.routers import DefaultRouter
from social.api.views import (
    CoupleConnectionRequestView,
    CoupleConnectionView,
    CoupleAPIView,
    CoupleProfileAPIView,
    CoupleMomentView,
    UserPreferenceView,
    find_partner,
    have_couple_connection_requested,
    is_engaged,
)

from social.api.moment_views import MomentNoteView
from social.api.settings import SettingsContext, SettingsDisconnect, SettingsPartnerNickname
from social.api.partner_profiles import PartnerProfileDetail
from social.api.moment_drafts import MomentDraftView
from social.api.sparks import SparkView
from social.api.challenges import ChallengeView
from social.api.plans import PlanView
from social.api.date_ideas import DateIdeaView
from social.api.couple_status import CoupleStatusView
from social.api.couple_views import CoupleFaveDetail, CoupleFaveList, CoupleFeedView, CoupleMomentSequence, CoupleFeedCheck

social_routers = DefaultRouter()
social_routers.register("date-ideas", DateIdeaView, basename="date-ideas")
social_routers.register("couple-status", CoupleStatusView, basename="couple-status")
social_routers.register("plans", PlanView, basename="plans")
social_routers.register("challenges", ChallengeView, basename="challenges")
social_routers.register("sparks", SparkView, basename="sparks")
social_routers.register("moment-notes", MomentNoteView, basename="moment_notes")
social_routers.register("moment-drafts", MomentDraftView, basename="moment_drafts")

social_routers.register("connect-couple", CoupleConnectionView, basename="coupleConnectionView")
social_routers.register("update-couple", CoupleAPIView, basename="updateCoupleView")
social_routers.register("couple-connection", CoupleConnectionRequestView, basename="coupleConnectionRequestView")
social_routers.register("user-preferences", UserPreferenceView, basename="user_preferences")
social_routers.register("couple-moments", CoupleMomentView, basename="couple_moments")

from social.api.couple_profile_views import (ProfileDetail, ProfileSection, ProfileCover,
    ProfileMemberPhoto, ProfileHistory, ProfileCoverChoices, ProfilePlans, ProfilePlanDetail, ProfileStoryInvite)

from social.api.moment_videos import VideoUpload, VideoChunkUpload, VideoComplete, VideoRetry, VideoPlayback, VideoStream

from social.api.public_follows import CoupleFollowDetail, CoupleFollowerList

urlpatterns = [
    path("couple-follows/<str:couple_id>/", CoupleFollowDetail.as_view(), name="couple-follow-detail"),
    path("couple-followers/", CoupleFollowerList.as_view(), name="couple-followers"),
    path("settings/", SettingsContext.as_view(), name="settings-context"),
    path("settings/disconnect/", SettingsDisconnect.as_view(), name="settings-disconnect"),
    path("settings/partner-nickname/", SettingsPartnerNickname.as_view(), name="settings-partner-nickname"),
    path("moment-drafts/<uuid:draft_id>/videos/<uuid:video_id>/", VideoUpload.as_view()),
    path("moment-drafts/<uuid:draft_id>/videos/<uuid:video_id>/chunks/<int:offset>/", VideoChunkUpload.as_view()),
    path("moment-drafts/<uuid:draft_id>/videos/<uuid:video_id>/complete/", VideoComplete.as_view()),
    path("moment-drafts/<uuid:draft_id>/videos/<uuid:video_id>/retry/", VideoRetry.as_view()),
    path("moment-videos/<uuid:video_id>/playback/", VideoPlayback.as_view()),
    path("moment-video-stream/<uuid:video_id>/<str:name>", VideoStream.as_view()),
    # All former dating list/detail/action paths return a non-mutating 410.
    # Personal preferences and phone-based couple invitations are preserved.
    re_path(r"^(?:connect-single|single-connection|user-suggestions|get-suggestion-profile)(?:/.*)?$", RetiredDatingView.as_view(), name="retired-dating"),
    path("profiles/<int:couple_id>/story-invites/", ProfileStoryInvite.as_view(), name="profile-story-invite"),
    path("profiles/living/photos/<int:photo_id>/", OwnPhoto.as_view(), name="living-own-photo"),
    path("profiles/living/", LivingProfile.as_view(), name="living-profile"),
    path("profiles/me/", ProfileDetail.as_view(), name="profile-self"),
    path("profiles/<int:couple_id>/", ProfileDetail.as_view(), name="profile-detail"),
    path("profiles/<int:couple_id>/sections/<str:section>/", ProfileSection.as_view(), name="profile-section"),
    path("profiles/<int:couple_id>/cover/", ProfileCover.as_view(), name="profile-cover"),
    path("profiles/<int:couple_id>/cover-choices/", ProfileCoverChoices.as_view(), name="profile-cover-choices"),
    path("profiles/<int:couple_id>/members/<int:user_id>/photo/", ProfileMemberPhoto.as_view(), name="profile-member-photo"),
    path("profiles/<int:couple_id>/history/", ProfileHistory.as_view(), name="profile-history"),
    path("profiles/<int:couple_id>/plans/", ProfilePlans.as_view(), name="profile-plans"),
    path("profiles/<int:couple_id>/plans/<int:plan_id>/", ProfilePlanDetail.as_view(), name="profile-plan"),
    path("couple-faves/", CoupleFaveList.as_view(), name="couple-faves"),
    path("couple-feed/visible/", CoupleFeedCheck.as_view(), name="couple-feed-check"),
    path("couple-faves/<str:couple_id>/", CoupleFaveDetail.as_view(), name="couple-fave-detail"),
    path("couple-feed/", CoupleFeedView.as_view(), name="couple-feed"),
    path("couple-moments/sequence/", CoupleMomentSequence.as_view(), name="couple-moment-sequence"),
    path("couple-profile/", CoupleProfileAPIView.as_view(), name="couple-profile"),
    path("", include(social_routers.urls)),
    path("find-partner/", find_partner, name="find-partner"),
    path("partner-profiles/<int:user_id>/", PartnerProfileDetail.as_view(), name="partner-profile-detail"),
    path("have-couple-connection-requested/", have_couple_connection_requested, name="have-couple-connection-requested"),
    path("is-user-engaged/", is_engaged, name="is-user-engaged"),
]
