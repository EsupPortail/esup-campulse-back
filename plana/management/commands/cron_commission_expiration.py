"""Daily CRON command to automatically process some projects in commissions."""

from django.db import transaction
from django.conf import settings
from django.contrib.sites.shortcuts import get_current_site
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.translation import gettext as _

from plana.apps.commissions.models.commission import Commission
from plana.apps.projects.models.project import Project
from plana.apps.projects.models.project_commission_fund import ProjectCommissionFund
from plana.libs.mail_template.models import MailTemplate
from plana.utils import send_mail


def expire_draft_projects():
    expired_commissions = Commission.objects.filter(submission_date__lt=timezone.localdate())
    expired_commissions.update(is_open_to_projects=False)

    ProjectCommissionFund.objects.filter(
        project__project_status=Project.ProjectStatus.PROJECT_DRAFT,
        commission_fund__commission_id__in=expired_commissions.values_list("id"),
    ).delete()


def expire_draft_processed_projects():
    """
    All projects still in status "PROJECT_DRAFT_PROCESSED" while their commission edition_date is gone are rejected.
    All their ProjectCommissionFund are rejected too.
    A notification is sent for each project to inform their bearer.
    """
    template = MailTemplate.objects.get(code="USER_OR_ASSOCIATION_PROJECT_REJECTION")
    current_site = get_current_site(None)
    context = {"site_domain": current_site.domain, "site_name": current_site.name}
    mail_subject = _("Automatic action") + f" : {template.subject}"

    # Needed because of lazy queryset for the for loop
    projects_ids = list(
        Project.objects.filter(
            project_status=Project.ProjectStatus.PROJECT_DRAFT_PROCESSED,
            projectcommissionfund__commission_fund__commission__edition_date__lt=timezone.localdate()
        ).values_list("pk", flat=True).distinct()
    )

    with transaction.atomic():
        Project.objects.filter(pk__in=projects_ids).update(project_status=Project.ProjectStatus.PROJECT_REJECTED)
        ProjectCommissionFund.objects.filter(project_id__in=projects_ids).update(is_validated_by_admin=False)

    projects = Project.objects.filter(pk__in=projects_ids)
    for project in projects:
        commission = project.commission

        context.update({
            "project_name": project.name,
            "commission_name": commission.name,
            "commission_date": commission.commission_date,
            "manager_email_address": ','.join(project.get_project_default_manager_emails())
        })

        send_mail(
            from_=settings.DEFAULT_FROM_EMAIL,
            to_=project.get_project_owner_data().get("email"),
            subject=mail_subject.replace("{{ site_name }}", context["site_name"]),
            message=template.parse_vars(None, None, context),
        )


class Command(BaseCommand):
    help = _(
        """
        Actions done on projects linked to commissions :
        - 1 - Deletes all ProjectCommissionFunds between Projects with PROJECT_DRAFT status and Commissions with expired submission_date.
        - 2 - Rejects all Projects with PROJECT_DRAFT_PROCESSED status and Commissions with expired edition_date.
        """
    )

    def handle(self, *args, **options):
        # 1 - Deleting pcf for draft projects on a past commission
        try:
            expire_draft_projects()
        except Exception as error:
            self.stdout.write(self.style.ERROR(f"Error : {error}"))

        # 2 Rejecting draft processed projects on a closed commission
        try:
            expire_draft_processed_projects()
        except Exception as error:
            self.stdout.write(self.style.ERROR(f"Error : {error}"))
