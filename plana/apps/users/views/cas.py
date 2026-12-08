"""Special views dedicated to CAS login and operations."""

from django.conf import settings
from django.contrib.sites.shortcuts import get_current_site
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import exceptions, generics, permissions

from plana.apps.history.models import History
from plana.apps.users.models import User
from plana.apps.users.serializers.user import CustomCASDataRegisterSerializer
from plana.libs.mail_template.models import MailTemplate
from plana.utils import send_mail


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
