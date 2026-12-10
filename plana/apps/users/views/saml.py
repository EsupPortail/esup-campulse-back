"""SAML2 auth dedicated views."""

from django.conf import settings
from django.shortcuts import redirect
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken


class Saml2JwtCallbackView(APIView):
    """Generate user JWT at the end of the SAML2 login workflow and set it as a cookie in response."""
    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        refresh = RefreshToken.for_user(request.user)
        response = redirect(settings.FRONTEND_SAML_REDIRECT_URL)

        secure = not settings.DEBUG
        samesite = "None" if secure else "Lax"

        response.set_cookie(
            key="access_token",
            value=str(refresh.access_token),
            httponly=True,
            secure=secure,
            samesite=samesite,
            max_age=int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()),
            path="/",
        )
        response.set_cookie(
            key="refresh_token",
            value=str(refresh),
            httponly=True,
            secure=secure,
            samesite=samesite,
            max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
            path="/",
        )
        return response
