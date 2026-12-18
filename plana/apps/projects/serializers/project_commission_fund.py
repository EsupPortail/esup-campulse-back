"""Serializers describing fields used on project commission fund table."""

from django.conf import settings
from django.contrib.sites.shortcuts import get_current_site
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from plana.apps.commissions.models import CommissionFund
from plana.apps.commissions.serializers.commission_fund import CommissionFundReadOnlySerializer
from plana.apps.projects.models import ProjectComment
from plana.apps.projects.models.project import Project
from plana.apps.projects.models.project_commission_fund import ProjectCommissionFund
from plana.apps.projects.notifications import send_pcf_notification_mail_with_attachments, \
    send_project_status_update_notification
from plana.libs.mail_template.models import MailTemplate
from plana.utils import send_mail


class ProjectCommissionFundSerializer(serializers.ModelSerializer):
    """Main serializer."""

    project = serializers.PrimaryKeyRelatedField(queryset=Project.visible_objects.all())
    commission_fund = serializers.PrimaryKeyRelatedField(queryset=CommissionFund.objects.all())

    class Meta:
        model = ProjectCommissionFund
        fields = "__all__"


class ProjectCommissionFundMinimalDataSerializer(serializers.ModelSerializer):
    """Main serializer."""
    commission_fund = CommissionFundReadOnlySerializer(read_only=True)

    class Meta:
        model = ProjectCommissionFund
        fields = ["pk", "project_id", "is_validated_by_admin", "amount_earned", "amount_asked", "commission_fund", "is_first_edition"]


class BaseProjectCommissionFundValidationSerializer(serializers.Serializer):
    def validate(self, data):
        if not self.instance.project.project_status == Project.ProjectStatus.PROJECT_PROCESSING:
            raise serializers.ValidationError({"project_status": _("Cannot update the validation of a ProjectCommissionFund for a not processing project.")})
        if self.instance.is_validated_by_admin is not None:
            raise serializers.ValidationError({"workflow": _("Cannot update the validation of a ProjectCommissionFund when a decision has already been made.")})
        return data

    def update(self, instance, validated_data):
        request = self.context.get("request")

        # Data update
        with transaction.atomic():
            instance.is_validated_by_admin = validated_data.get("is_validated_by_admin", None)
            instance.save()
            instance.project.process_project_pcf_admin_validation_status_update(request=request)
            if validated_data.get("comment"):
                ProjectComment.objects.create(
                    text=validated_data["comment"],
                    is_visible=validated_data.get("is_visible", False),
                    user=request.user,
                    project=instance.project
                )

            # Send comment notification to project owner if needed
            if validated_data.get("comment") and validated_data.get("is_visible"):
                current_site = get_current_site(request)
                context = {
                    "site_domain": current_site.domain,
                    "site_name": current_site.name,
                    "comment": validated_data["comment"],
                    "project_name": instance.project.name,
                }
                template = MailTemplate.objects.get(code="USER_OR_ASSOCIATION_PROJECT_COMMENT")
                transaction.on_commit(
                    lambda: send_mail(
                        from_=settings.DEFAULT_FROM_EMAIL,
                        to_=instance.project.get_project_owner_data().get("email"),
                        subject=template.subject.replace("{{ site_name }}", context["site_name"]),
                        message=template.parse_vars(request.user, request, context),
                    )
                )

        return instance


class ProjectCommissionFundValidationSerializer(BaseProjectCommissionFundValidationSerializer):
    comment = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    is_visible = serializers.BooleanField(default=False)

    def validate(self, data):
        super_data = super().validate(data)
        super_data["is_validated_by_admin"] = True
        return super_data


class ProjectCommissionFundRejectionSerializer(BaseProjectCommissionFundValidationSerializer):
    comment = serializers.CharField(allow_blank=False, trim_whitespace=True, required=True)

    def validate(self, data):
        super_data = super().validate(data)
        super_data["is_visible"] = True
        super_data["is_validated_by_admin"] = False
        return super_data


class ProjectCommissionFundAllocationSerializer(serializers.ModelSerializer):
    comment = serializers.CharField(allow_blank=False, trim_whitespace=True, required=True)
    amount_earned = serializers.IntegerField(required=True, allow_null=False)

    class Meta:
        model = ProjectCommissionFund
        fields = ["amount_earned", "comment"]

    def validate(self, data):
        if not self.instance.project.project_status == Project.ProjectStatus.PROJECT_VALIDATED:
            raise serializers.ValidationError({
                "workflow": _("Cannot allocate funds of a ProjectCommissionFund for a not validated project.")
            })

        if self.instance.amount_earned is not None:
            raise serializers.ValidationError({"already_allocated": _("Cannot change the amount allocated once defined.")})

        if not self.instance.is_validated_by_admin:
            raise serializers.ValidationError({
                "not_validated": _("Cannot allocate funds to a not validated project commission fund.")
            })

        return data

    def update(self, instance, validated_data):
        request = self.context.get("request")

        # Data update
        with transaction.atomic():
            instance = super().update(instance, validated_data)
            instance.project.process_project_pcf_amount_earned_status_update()
            ProjectComment.objects.create(
                text=validated_data["comment"],
                is_visible=True,
                user=request.user,
                project=instance.project
            )

            # Send allocation notification to project owner
            notification_type = "REJECTION" if instance.amount_earned == 0 else "ATTRIBUTION"
            transaction.on_commit(
                lambda: send_pcf_notification_mail_with_attachments(
                    request=request,
                    pcf=instance,
                    notification_type=notification_type
                )
            )

        return instance


class BaseProjectCommissionFundReviewValidationSerializer(serializers.Serializer):
    """Base serializer for project review validation from multiple funds."""
    def validate(self, data):
        if not self.instance.project.project_status == Project.ProjectStatus.PROJECT_REVIEW_PROCESSING:
            raise serializers.ValidationError({"project_status": _("Cannot update the validation of a ProjectCommissionFund for a not processing project review.")})
        if self.instance.is_review_validated_by_admin is not None:
            raise serializers.ValidationError({"workflow": _("Cannot update a project review validation for a fund when a decision has already been made.")})
        if self.instance.amount_earned is None or self.instance.amount_earned == 0:
            raise serializers.ValidationError({"not_allocated": _("Cannot update the project review validation for a not allocated ProjectCommissionFund.")})

        return data


class ProjectCommissionFundReviewValidationSerializer(BaseProjectCommissionFundReviewValidationSerializer):
    comment = serializers.CharField(allow_blank=True, trim_whitespace=True, required=False)
    is_visible = serializers.BooleanField(default=False)

    def validate(self, data):
        super_data = super().validate(data)
        return super_data

    def update(self, instance, validated_data):
        request = self.context.get("request")

        # Data update
        with transaction.atomic():
            instance.is_review_validated_by_admin = True
            instance.save()
            instance.project.process_project_pcf_review_admin_validation_status_update(request=request)
            if validated_data.get("comment"):
                ProjectComment.objects.create(
                    text=validated_data["comment"],
                    is_visible=validated_data.get("is_visible", False),
                    user=request.user,
                    project=instance.project
                )

            # Send comment notification to project owner if needed
            if validated_data.get("comment") and validated_data.get("is_visible"):
                current_site = get_current_site(request)
                context = {
                    "site_domain": current_site.domain,
                    "site_name": current_site.name,
                    "comment": validated_data["comment"],
                    "project_name": instance.project.name,
                }
                template = MailTemplate.objects.get(code="USER_OR_ASSOCIATION_PROJECT_COMMENT")
                transaction.on_commit(
                    lambda: send_mail(
                        from_=settings.DEFAULT_FROM_EMAIL,
                        to_=instance.project.get_project_owner_data().get("email"),
                        subject=template.subject.replace("{{ site_name }}", context["site_name"]),
                        message=template.parse_vars(request.user, request, context),
                    )
                )

        return instance


class ProjectCommissionFundReviewReturnSerializer(BaseProjectCommissionFundReviewValidationSerializer):
    comment = serializers.CharField(allow_blank=False, trim_whitespace=True, required=True)

    def validate(self, data):
        super_data = super().validate(data)
        super_data["is_review_validated_by_admin"] = None
        return super_data

    def update(self, instance, validated_data):
        request = self.context["request"]
        with transaction.atomic():
            # No instance save here because is_review_validated_by_admin shoulda stay None
            # Save new project status
            project = instance.project
            project.project_status = Project.ProjectStatus.PROJECT_REVIEW_DRAFT_PROCESSED
            project.save()

            # Create mandatory comment
            ProjectComment.objects.create(
                text=validated_data["comment"],
                is_visible=True,
                user=request.user,
                project=project
            )

            # Send notification email (only when all actions done)
            transaction.on_commit(
                lambda: send_project_status_update_notification(request=request, project_obj=project, comment=validated_data["comment"])
            )
        return instance


# TODO : remove workflow-only fields
class ProjectCommissionFundDataSerializer(serializers.ModelSerializer):
    """Fields that can be updated by project's bearer or validator."""

    class Meta:
        model = ProjectCommissionFund
        fields = [
            "is_first_edition",
            "amount_asked_previous_edition",
            "amount_earned_previous_edition",
            "amount_asked",
            "amount_earned",
            "is_validated_by_admin",
            "commission_fund_id",
            "project_id",
        ]

    def validate(self, data):
        request = self.context.get("request")
        # amount_earned and is_validated_by_admin are two fields used for different processes, should never be given together in workflow
        if "amount_earned" in data and "is_validated_by_admin" in data:
            raise serializers.ValidationError({"workflow_inconsistency": _("Cannot setup an admin validation and an amount earned at the same time.")})

        # Checking bearer and validator fields
        if (
            not request.user.has_perm("projects.change_projectcommissionfund_as_bearer")
            and (ProjectCommissionFund.get_bearer_fields() & data.keys())
        ):
            raise serializers.ValidationError({"forbidden_bearer_fields": _("Not allowed to update bearer fields for this project's commission.")})
        if (
            not request.user.has_perm("projects.change_projectcommissionfund_as_validator")
            and (ProjectCommissionFund.get_validator_fields() & data.keys())
        ):
            raise serializers.ValidationError({"forbidden_validator_fields": _("Not allowed to update validator fields for this project's commission.")})

        # Checking edition date if bearer edit
        if request.user.has_perm("projects.change_projectcommissionfund_as_bearer") and not self.instance.project.can_still_be_edited_by_bearer():
            raise serializers.ValidationError({"past_edition_date": _("Edition date for this commission is gone.")})

        return data

    def update(self, instance, validated_data):
        request = self.context.get("request")
        instance = super().update(instance, validated_data)
        # Sending notification emails to project owner and project managers
        if "amount_earned" in validated_data:
            notification_type = "REJECTION" if instance.amount_earned == 0 else "ATTRIBUTION"
            send_pcf_notification_mail_with_attachments(request=request, pcf=instance, notification_type=notification_type)
            instance.project.process_project_pcf_amount_earned_status_update()

        if "is_validated_by_admin" in validated_data:
            instance.project.process_project_pcf_admin_validation_status_update(request=request)

        return instance
