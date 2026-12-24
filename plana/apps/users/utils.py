"""Utils file for users app"""
from urllib.parse import urlsplit

from allauth.account.forms import default_token_generator
from allauth.account.utils import user_pk_to_url_str
from django.conf import settings


def build_password_reset_url(user):
    """Build frontend password reset url for a given user"""
    # Encode user id
    uid = user_pk_to_url_str(user)
    # Generate unique token
    token = default_token_generator.make_token(user)
    # Build frontend url
    base_url = settings.EMAIL_TEMPLATE_FRONTEND_URL.rstrip("/")
    path = settings.EMAIL_TEMPLATE_PASSWORD_RESET_PATH.lstrip("/")

    return f"{base_url}/{path}?uid={uid}&token={token}"


def target_origin(url: str) -> str:
    """Return the lowercased `scheme://host[:port]` origin for HTTP(S) URLs, or `""` otherwise."""
    p = urlsplit((url or "").strip())
    return f"{p.scheme}://{p.netloc}".lower() if p.scheme in {"http", "https"} and p.netloc else ""


def resolve_target(raw_next: str, request) -> str:
    """Resolve and validate the post-OIDC redirect URL against the backend or frontend origin."""
    front = settings.FRONTEND_BASE_URL.rstrip("/")
    default = front
    raw = (raw_next or "").strip()
    if not raw:
        return default

    p = urlsplit(raw)
    if not p.scheme and not p.netloc and raw.startswith("/") and not raw.startswith("//"):
        return f"{request.scheme}://{request.get_host()}{raw}" if raw.startswith("/admin/") else f"{front}{raw}"

    allowed = {f"{request.scheme}://{request.get_host()}".lower(), target_origin(front)}
    return raw if target_origin(raw) in allowed else default
