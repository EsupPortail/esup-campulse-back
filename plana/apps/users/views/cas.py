"""Special views dedicated to CAS login and operations."""
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.sites.shortcuts import get_current_site
from django.db import transaction
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, generics, permissions, status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated, AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework.views import APIView

from allauth.socialaccount.providers.openid_connect.provider import OpenIDConnectProvider

from plana.apps.history.models import History
from plana.apps.users.models import User
from plana.apps.users.serializers.user import CustomCASDataRegisterSerializer
from plana.apps.users.utils import target_origin
from plana.libs.mail_template.models import MailTemplate
from plana.utils import send_mail


def _delete_jwt_cookies(response):
    """Deletes JWT cookies in response"""
    cookie_kwargs = {
        "path": "/",
        "samesite": "None",
    }
    for name in ("access_token", "refresh_token"):
        response.delete_cookie(name, **cookie_kwargs)


class CASOpenIDConnectAdapter(OpenIDConnectProvider.oauth2_adapter_class):
    def __init__(self, request):
        super().__init__(request, provider_id="cas")


class OidcJwtCallbackView(APIView):
    """Generate user JWT at the end of the OIDC login workflow and set it as a cookie in response."""
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        front = settings.FRONTEND_BASE_URL.rstrip("/")
        target = request.session.pop("oidc_target", None) or f"{front}/login"
        req_origin = f"{request.scheme}://{request.get_host()}".lower()
        is_admin = target_origin(target) == req_origin and urlsplit(target).path.startswith("/admin/")

        if not request.user.is_authenticated:
            return redirect("/admin/login/" if is_admin else f"{front}/login")
        if is_admin:
            return redirect(target if request.user.is_staff else "/admin/login/")

        refresh = RefreshToken.for_user(request.user)
        response = redirect(target)
        kwargs = {
            "httponly": True,
            "samesite": "None",
            "secure": True,
            "path": "/",
        }

        response.set_cookie(
            key="access_token",
            value=str(refresh.access_token),
            max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
            **kwargs
        )
        response.set_cookie(
            key="refresh_token",
            value=str(refresh),
            max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
            **kwargs
        )

        return response


class OidcLogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get("refresh_token")
        if raw_refresh:
            try:
                RefreshToken(raw_refresh).blacklist()
            except (TokenError, AttributeError):
                # Ignore if already expired / not valid
                pass

        if request.user.is_authenticated:
            logout(request)

        response = Response({"detail": "Logged out."}, status=200)
        _delete_jwt_cookies(response)
        return response


class CookieTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get("refresh_token")
        if not refresh_token:
            return Response({"detail": "Refresh token cookie missing."}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = self.get_serializer(data={"refresh": refresh_token})
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, InvalidToken):
            response = Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_401_UNAUTHORIZED)
            _delete_jwt_cookies(response)
            return response

        access_token = serializer.validated_data["access"]
        response = Response({"detail": "Token refreshed."}, status=status.HTTP_200_OK)

        kwargs = {
            "httponly": True,
            "samesite": "None",
            "secure": True,
            "path": "/",
        }

        response.set_cookie(
            key="access_token",
            value=access_token,
            max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
            **kwargs
        )

        # If ROTATE_REFRESH_TOKENS=True in SIMPLE_JWT, a new refresh is returned
        new_refresh = serializer.validated_data.get("refresh")
        if new_refresh:
            response.set_cookie(
                key="refresh_token",
                value=new_refresh,
                max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
                **kwargs
            )

        return response

#class PKCEOAuth2Client(OAuth2Client):
#    """OAuth2 client that forwards the PKCE ``code_verifier`` to the token endpoint.
#
#    dj-rest-auth's ``SocialLoginSerializer`` only passes the authorization
#    ``code`` to ``get_access_token()`` and silently drops the ``code_verifier``
#    sent by the frontend. When CAS is configured with PKCE, the token exchange
#    fails (``invalid_grant``) because the verifier is missing. This client
#    recovers the verifier from the request body and forwards it to CAS.
#    """
#
#    def get_access_token(self, code, pkce_code_verifier=None, extra_data=None):
#        if pkce_code_verifier is None:
#            pkce_code_verifier = self._extract_code_verifier()
#        return super().get_access_token(
#            code, pkce_code_verifier=pkce_code_verifier, extra_data=extra_data
#        )
#
#    def _extract_code_verifier(self):
#        """Read ``code_verifier`` from the JSON request body (sent by the frontend)."""
#        try:
#            payload = json.loads(self.request.body) if self.request.body else {}
#        except (ValueError, TypeError):
#            return None
#        if isinstance(payload, dict):
#            return payload.get("code_verifier")
#        return None


class CASDataRegisterView(generics.UpdateAPIView):
    queryset = User.objects.all()
    serializer_class = CustomCASDataRegisterSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["patch"]

    def get_object(self):
        user = self.request.user
        if user.is_validated_by_admin or not user.is_cas_user:
            raise exceptions.PermissionDenied(
                detail=_("Cannot update registration data for an already validated account or a local account.")
            )
        return user

    @transaction.atomic
    def perform_update(self, serializer):
        serializer.save()

        # Send manager notification email when data submitted
        current_site = get_current_site(self.request)
        context = {"site_domain": current_site.domain, "site_name": current_site.name, "account_url": (
            f"{settings.EMAIL_TEMPLATE_FRONTEND_URL}{settings.EMAIL_TEMPLATE_ACCOUNT_VALIDATE_PATH}{self.request.user.pk}"
        )}
        History.objects.create(action_title="USER_REGISTERED", action_user_id=self.request.user.pk)
        template = MailTemplate.objects.get(code="MANAGER_ACCOUNT_LDAP_CREATION")
        send_mail(
            from_=settings.DEFAULT_FROM_EMAIL,
            to_=self.request.user.get_user_default_manager_emails(),
            subject=template.subject.replace("{{ site_name }}", context["site_name"]),
            message=template.parse_vars(self.request.user, self.request, context),
        )
