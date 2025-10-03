from django.urls import path
from ..views.locations import (
    LocationListView,
    LocationDetailView,
    ChekinForLocationView,
    SavedLocationListView,
    ClaimBusinessView,
    ApproveClaimView,
    UnclaimBusinessView,
    MenuView,
    OwnerPhotoListCreateView,
    OwnerPinPhotoView,
    OwnerDeletePhotoView,
    PromotionListCreateView,
    PromotionDetailView,
    CommentForPromotionListView,
    CustomerPhotoView,
    ReportPhotoView,
    ListClaimRequestsView,
    RejectClaimView


)
from generic.views.flags import FlagForLocationListView
from generic.views.follows import FollowForLocationListView

urlpatterns = [
    path("", LocationListView.as_view(), name="locations-list"),
    # path("<uuid:location_uid>/", LocationDetailView.as_view(), name="location-detail"),
    path("<uuid:location_uid>/<uuid:member_uid>/", LocationDetailView.as_view(), name="location-detail"),
    path(
        "<uuid:location_uid>/checkins/",
        ChekinForLocationView.as_view(),
        name="list-checkins",
    ),
    path(
        "<uuid:location_uid>/flags/",
        FlagForLocationListView.as_view(),
        name="location-flags",
    ),
    path(
        "<uuid:location_uid>/follows/",
        FollowForLocationListView.as_view(),
        name="location-follows",
    ),
    path(
        "<uuid:location_uid>/save/",
        SavedLocationListView.as_view(),
        name="location-save",
    ),
    path("<uuid:location_uid>/<uuid:member_uid>/claim-business/", ClaimBusinessView.as_view(), name="claim-business"),
    path("<uuid:location_uid>/list-claim-business/",ListClaimRequestsView.as_view(), name = "list-claim-business"),
    # path("<uuid:location_uid>/networks/<uuid:network_uid>/approve-business/", ApproveClaimView.as_view(), name="approve-claim"),
    path("claims/<uuid:claim_uid>/owner-assign/",ApproveClaimView.as_view(), name="approve-claim"),
    path("claims/<uuid:claim_uid>/claim-reject/",RejectClaimView.as_view(), name="claim-reject"),
    path("<uuid:location_uid>/<uuid:member_uid>/unclaim-business/", UnclaimBusinessView.as_view(), name="unclaim-business"),
    path("<uuid:location_uid>/<uuid:member_uid>/menu/", MenuView.as_view(), name="location-menu"),

    path("<uuid:location_uid>/<uuid:member_uid>/photos/",OwnerPhotoListCreateView.as_view(),name="owner-photo-list-create"),
    path("<uuid:location_uid>/<uuid:member_uid>/photos/<int:photo_id>/pin/",OwnerPinPhotoView.as_view(),name="owner-photo-pin"),
    path("<uuid:location_uid>/<uuid:member_uid>/photos/delete/",OwnerDeletePhotoView.as_view(),name="owner-photo-delete"),
    path("<uuid:location_uid>/<uuid:member_uid>/customer/photos/",CustomerPhotoView.as_view(),name="customer-photo-upload"),
    path("<uuid:location_uid>/<uuid:member_uid>/promotions/", PromotionListCreateView.as_view(), name="promotion"),
    path("<uuid:location_uid>/<uuid:member_uid>/promotions/<uuid:promotion_uid>/", PromotionDetailView.as_view(), name="promotion"),
    path("promotions/<uuid:promotion_uid>/comments/", CommentForPromotionListView.as_view(), name="promotion-comments"),
    path("<uuid:location_uid>/<uuid:member_uid>/photos/<int:photo_id>/report/",ReportPhotoView.as_view(),name="report-photo"),
]
