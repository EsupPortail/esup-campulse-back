"""List of URLs linked to operations that can be done on users and users related models."""

from django.conf import settings
from django.urls import include, path, re_path

from .views.association_user import (
    AssociationUserListCreate,
    AssociationUserRetrieve,
    AssociationUserUpdateDestroy,
)
from .views.cas import CASDataRegisterView, OidcLogoutView, OidcJwtCallbackView, CookieTokenRefreshView
from .views.external import ExternalUserList
from .views.group_institution_fund_user import (
    GroupInstitutionFundUserDestroy,
    GroupInstitutionFundUserDestroyWithFund,
    GroupInstitutionFundUserDestroyWithInstitution,
    GroupInstitutionFundUserListCreate,
    GroupInstitutionFundUserRetrieve,
)
from .views.user import UserListCreate, UserRetrieveUpdateDestroy
from .views.user_auth import (
    PasswordResetConfirm,
    RegisterView,
    UserAuthVerifyEmailView,
    UserAuthView,
)

urlpatterns = [
    path("", UserListCreate.as_view(), name="user_list_create"),
    path("<int:pk>", UserRetrieveUpdateDestroy.as_view(), name="user_detail"),
    path('accounts/', include('allauth.urls')),
    path("auth/oidc/login/complete/", OidcJwtCallbackView.as_view(), name="oidc_jwt_callback"),
    path("auth/oidc/logout/", OidcLogoutView.as_view(), name="oidc_logout"),
    path("auth/token/refresh/", CookieTokenRefreshView.as_view(), name="jwt_token_refresh"),
    path("auth/user/", UserAuthView.as_view(), name="rest_user_details"),
    path("auth/registration/", RegisterView.as_view(), name="rest_user_registration"),
    path("auth/registration/cas/", CASDataRegisterView.as_view(), name="rest_user_registration_cas_data"),
    path("auth/", include("dj_rest_auth.urls")),
    re_path(
        r"auth/password/reset/confirm/(?P<uidb64>[0-9A-Za-z_\-]+)/(?P<token>[0-9A-Za-z]{1,13}-[0-9A-Za-z]{1,32})/$",
        PasswordResetConfirm.as_view(),
        name="password_reset_confirm",
    ),
    path(
        "auth/registration/verify-email/",
        UserAuthVerifyEmailView.as_view(),
        name="rest_verify_email",
    ),
    path("auth/registration/", include("dj_rest_auth.registration.urls")),
    path(
        "associations/",
        AssociationUserListCreate.as_view(),
        name="association_user_list_create",
    ),
    path(
        "<int:user_id>/associations/",
        AssociationUserRetrieve.as_view(),
        name="association_user_retrieve",
    ),
    path(
        "<int:user_id>/associations/<int:association_id>",
        AssociationUserUpdateDestroy.as_view(),
        name="association_user_update_destroy",
    ),
    path(
        "groups/",
        GroupInstitutionFundUserListCreate.as_view(),
        name="group_institution_fund_user_list_create",
    ),
    path(
        "<int:user_id>/groups/",
        GroupInstitutionFundUserRetrieve.as_view(),
        name="group_institution_fund_user_retrieve",
    ),
    path(
        "<int:user_id>/groups/<int:group_id>",
        GroupInstitutionFundUserDestroy.as_view(),
        name="group_institution_fund_user_destroy",
    ),
    path(
        "<int:user_id>/groups/<int:group_id>/funds/<int:fund_id>",
        GroupInstitutionFundUserDestroyWithFund.as_view(),
        name="group_institution_fund_user_destroy_with_fund",
    ),
    path(
        "<int:user_id>/groups/<int:group_id>/institutions/<int:institution_id>",
        GroupInstitutionFundUserDestroyWithInstitution.as_view(),
        name="group_institution_fund_user_destroy_with_institution",
    ),
]

if settings.LDAP_ENABLED:
    urlpatterns += [
        path("external/", ExternalUserList.as_view(), name="external_user_list"),
    ]
