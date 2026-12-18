"""Serializers describing fields used on projects."""

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from plana.apps.associations.serializers.association import AssociationMandatoryDataSerializer
from plana.apps.commissions.models import Commission, CommissionFund
from plana.apps.commissions.serializers.commission import CommissionMinimalDataSerializer
from plana.apps.documents.models.document import Document
from plana.apps.documents.models.document_upload import DocumentUpload
from plana.apps.projects.models import ProjectCommissionFund, ProjectComment
from plana.apps.projects.models.project import Project
from plana.apps.projects.serializers.category import CategorySerializer
from plana.apps.projects.serializers.project_commission_fund import ProjectCommissionFundMinimalDataSerializer
from plana.apps.projects.notifications import send_project_status_update_notification, \
    send_pcf_notification_mail_with_attachments
from plana.apps.projects.utils import get_missing_documents_names
from plana.apps.users.serializers.association_user import AssociationUserSerializer
from plana.apps.users.serializers.user import UserNameSerializer

BASE_PROJECT_FIELDS = [
    "id",
    "name",
    "planned_start_date",
    "planned_end_date",
    "planned_location",
    "user",
    "association",
    "association_user",
    "partner_association",
    "budget_previous_edition",
    "target_audience",
    "amount_students_audience",
    "amount_all_audience",
    "ticket_price",
    "student_ticket_price",
    "individual_cost",
    "goals",
    "summary",
    "planned_activities",
    "prevention_safety",
    "marketing_campaign",
    "sustainable_development",
]


class ProjectSerializer(serializers.ModelSerializer):
    """Main serializer."""

    categories = CategorySerializer(many=True, read_only=True)
    commission = CommissionMinimalDataSerializer(read_only=True)
    association = AssociationMandatoryDataSerializer(read_only=True)
    user = UserNameSerializer(read_only=True)
    association_user = AssociationUserSerializer(read_only=True)
    project_commission_funds = ProjectCommissionFundMinimalDataSerializer(many=True, read_only=True, source="projectcommissionfund_set")
    bearer_overdue_review_count = serializers.IntegerField(read_only=True)
    review_overdue_days = serializers.IntegerField(read_only=True)
    available_actions = serializers.SerializerMethodField("get_available_actions")

    def get_available_actions(self, project) -> list:
        """Returns a list of available actions for the project based on user and status."""
        return project.available_actions(self.context["request"].user)

    class Meta:
        model = Project
        fields = BASE_PROJECT_FIELDS + [
            "manual_identifier",
            "project_status",
            "creation_date",
            "edition_date",
            "categories",
            "commission",
            "processing_date",
            "project_commission_funds",
            "bearer_overdue_review_count",
            "review_overdue_days",
            "available_actions",
        ]


class ProjectCreateSerializer(serializers.ModelSerializer):
    """Serializer dedicated to project creation."""

    class Meta:
        model = Project
        fields = BASE_PROJECT_FIELDS

    def validate(self, data):
        association = data.get("association")
        user = data.get("user")
        association_user = data.get("association_user")
        request = self.context["request"]

        # Project global affectation consistency
        if not any([association, user, association_user]):
            raise serializers.ValidationError({
                "missing_affectation": _("An affectation must be provided for the new project (association or user)")
            })

        # Project user affectation consistency
        if user:
            if association or association_user:
                raise serializers.ValidationError({
                    "affectation_inconsistency": _("A project can only have one affectation (association or user).")
                })
            # TODO : Move into a proper helper or permission class
            if not user.is_active or not user.can_submit_projects:
                raise serializers.ValidationError({
                    "user_cannot_submit_projects": _("This user is not authorized to submit a project.")
                })
            if user.pk != request.user.pk:
                raise serializers.ValidationError({
                    "not_self_user": _("A user project cannot be created for another user.")
                })

        # Project association affectation consistency
        if association:
            # TODO : Move into a proper helper or permission class
            if not request.user.is_president_in_association(association.pk):
                raise serializers.ValidationError({
                    "not_president": _("User not allowed to create a new project for this association.")
                })
            if not association.can_submit_projects or not association.is_enabled:
                raise serializers.ValidationError({
                    "asso_cannot_submit_projects": _("This association is not authorized to submit a project.")
                })
            if not association_user:
                raise serializers.ValidationError({
                    "missing_association_user": _("When association is provided, association_user must also be provided.")
                })
            if association.pk != association_user.association_id:
                raise serializers.ValidationError({
                    "association_user_inconsistency": _("The association user must be a member of the selected association.")
                })

        if association_user and not association:
            raise serializers.ValidationError({
                "missing_association": _("When association_user is provided, association must also be provided.")
            })

        # Base data rules
        if (
            data.get("amount_students_audience")
            and data.get("amount_all_audience")
            and data.get("amount_students_audience") > data.get("amount_all_audience")
        ):
            raise serializers.ValidationError({
                "audience_inconsistency": _("Number of students in audience cannot exceed number of all people in audience.")
            })

        if (
            data.get("planned_start_date")
            and data.get("planned_end_date")
            and data.get("planned_start_date") > data.get("planned_end_date")
        ):
            raise serializers.ValidationError({
                "dates_inconsistency": _("Can't set planned start date after planned end date.")
            })

        return data


class ProjectUpdateSerializer(serializers.ModelSerializer):
    """Main project update data serializer."""

    class Meta:
        model = Project
        fields = [f for f in BASE_PROJECT_FIELDS if f not in {"association", "user", "association_user", "categories", "commission"}]

    def validate(self, data):
        request = self.context["request"]
        # Base permissions
        # TODO : unittest
        if self.instance.project_status in Project.ProjectStatus.get_archived_project_statuses():
            raise serializers.ValidationError({"project_archived": _("Cannot update a finished project.")})

        if (
            request.user.has_perm("projects.change_project_as_validator")
            and self.instance.project_status in Project.ProjectStatus.get_unfinished_project_statuses()
        ):
            raise serializers.ValidationError({"unauthorized_validator_status": _("Not authorized to edit a draft project.")})

        if (
            not request.user.has_perm("projects.change_project_as_validator")
            and self.instance.project_status not in Project.ProjectStatus.get_unfinished_project_statuses()
        ):
            raise serializers.ValidationError({"unauthorized_bearer_status": _("Project is not a draft that can be edited.")})

        # Bearer edit of an already submitted project is only possible if its commission edition_date is not in the past
        if request.user.has_perm("projects.change_project_as_bearer") and not self.instance.can_still_be_edited_by_bearer():
            raise serializers.ValidationError({"past_edition_date": _("Edition date for this commission is gone.")})

        # Base data rules
        expired_project_commission_dates = ProjectCommissionFund.objects.filter(
            project_id=self.instance.id,
            commission_fund__commission__submission_date__lt=timezone.localdate()
        ).exists()
        if (
            expired_project_commission_dates
            and "planned_start_date" not in request.data
            and "planned_end_date" not in request.data
        ):
            raise serializers.ValidationError({"expired_commission": _("Project is linked to expired commissions.")})

        amount_student_audience = data.get("amount_students_audience") or self.instance.amount_students_audience
        amount_all_audience = data.get("amount_all_audience") or self.instance.amount_all_audience
        if amount_student_audience and amount_all_audience and amount_student_audience > amount_all_audience:
            raise serializers.ValidationError({
                "audience_inconsistency": _("Number of students in audience cannot exceed number of all people in audience.")
            })

        planned_start_date = data.get("planned_start_date") or self.instance.planned_start_date
        planned_end_date = data.get("planned_end_date") or self.instance.planned_end_date
        if planned_start_date and planned_end_date and planned_start_date > planned_end_date:
            raise serializers.ValidationError({
                "dates_inconsistency": _("Can't set planned start date after planned end date.")
            })
        return data


class ProjectPartialDataSerializer(serializers.ModelSerializer):
    """Serializer for project list."""

    commission = CommissionMinimalDataSerializer(many=False, read_only=True)
    budget_file = serializers.SerializerMethodField("get_budget_file")
    association = AssociationMandatoryDataSerializer(read_only=True)
    user = UserNameSerializer(read_only=True)
    association_user = AssociationUserSerializer(read_only=True)
    project_commission_funds = ProjectCommissionFundMinimalDataSerializer(many=True, read_only=True, source="projectcommissionfund_set")
    review_overdue_days = serializers.IntegerField(read_only=True)
    available_actions = serializers.SerializerMethodField("get_available_actions")

    @extend_schema_field(OpenApiTypes.STR)
    def get_budget_file(self, project):
        """Return a link to DocumentUploadFileRetrieve view for BUDGET_PREVISIONNEL."""
        try:
            budget_file = DocumentUpload.objects.get(
                document_id=Document.objects.get(acronym="BUDGET_PREVISIONNEL"), project_id=project.id
            )
            return reverse('document_upload_file_retrieve', args=[budget_file.id])
        except ObjectDoesNotExist:
            return None

    def get_available_actions(self, project) -> list:
        """Returns a list of available actions for the project based on user and status."""
        return project.available_actions(self.context["request"].user)

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "manual_identifier",
            "association",
            "user",
            "association_user",
            "commission",
            "planned_start_date",
            "planned_end_date",
            "edition_date",
            "project_status",
            "budget_file",
            "project_commission_funds",
            "review_overdue_days",
            "available_actions",
        ]


class BaseProjectWorkflowSerializer(serializers.ModelSerializer):
    """Base serializer for project workflow status transitions"""

    class Meta:
        model = Project
        fields = []

    def validate(self, data):
        project = self.instance
        # Cannot update project status if no commission to apply to
        if not project.commission:
            raise serializers.ValidationError({"no_commission": _("A project must be linked to a commission to update its status.")})
        return data


class ProjectSubmitSerializer(BaseProjectWorkflowSerializer):
    """Serializer for project submit workflow step transition"""

    def validate(self, data):
        super_data = super().validate(data)
        project = self.instance
        new_status = Project.ProjectStatus.PROJECT_PROCESSING
        if project.project_status not in Project.ProjectStatus.get_unfinished_project_statuses():
            raise serializers.ValidationError({"current_status": _("Cannot submit this project with its current status.")})

        # Only if commission edition_date is not in the past for bearer for some statuses
        if not project.can_still_be_edited_by_bearer():
            raise serializers.ValidationError({"past_edition_date": _("Edition date for this commission is gone.")})

        # Only if commission submission_date is not in the past for bearer for some statuses
        if not project.can_still_be_submitted_by_bearer():
            raise serializers.ValidationError({"past_submission_date": _("Submission date for this commission is gone.")})

        # Check if all requested documents were submitted to allow project status update
        if missing_documents_names := get_missing_documents_names(project, new_status):
            raise serializers.ValidationError({"missing_documents": _(f"Missing documents : {missing_documents_names}.")})

        super_data["processing_date"] = timezone.now()
        super_data["project_status"] = new_status
        return super_data

    def update(self, instance, validated_data):
        request = self.context["request"]
        with transaction.atomic():
            # Save new status + manual identifier for first submit
            project = super().update(instance, validated_data)
            project.apply_manual_identifier()

            # Send notification email (only when all actions done)
            transaction.on_commit(
                lambda: send_project_status_update_notification(request=request, project_obj=project)
            )
        return project


class ProjectReturnSerializer(BaseProjectWorkflowSerializer):
    """Serializer for project return workflow step transition, needs a mandatory comment"""
    comment = serializers.CharField(allow_blank=False, trim_whitespace=True, required=True)

    class Meta(BaseProjectWorkflowSerializer.Meta):
        fields = ["comment"]

    def validate(self, data):
        super_data = super().validate(data)
        project = self.instance
        if project.project_status != Project.ProjectStatus.PROJECT_PROCESSING:
            raise serializers.ValidationError({"current_status": _("Cannot return this project with its current status.")})
        super_data["project_status"] = Project.ProjectStatus.PROJECT_DRAFT_PROCESSED
        return super_data

    def update(self, instance, validated_data):
        request = self.context["request"]
        with transaction.atomic():
            # Save new status + manual identifier if needed
            project = super().update(instance, validated_data)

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
        return project


class ProjectRetakeSerializer(BaseProjectWorkflowSerializer):
    """Serializer for project retake workflow step transition"""

    def validate(self, data):
        super_data = super().validate(data)
        project = self.instance
        if project.project_status not in Project.ProjectStatus.get_unfinished_project_statuses():
            raise serializers.ValidationError({"current_status": _("Cannot retake this project with its current status.")})
        super_data["project_status"] = Project.ProjectStatus.PROJECT_PROCESSING
        return super_data


class ProjectTransferSerializer(serializers.ModelSerializer):
    """Serializer to transfer a project to someone else."""

    class Meta:
        model = Project
        fields = ["association_user"]
        extra_kwargs = {
            "association_user": {"required": True, "allow_null": False}
        }

    def validate(self, data):
        if self.instance.user:
            raise serializers.ValidationError({
                "affectation_inconsistency": _("A project can only have one affectation (association or user).")
            })
        if data["association_user"].association_id != self.instance.association_id:
            raise serializers.ValidationError({
                "association_user_inconsistency": _("The association user must be a member of the selected association.")
            })
        if self.instance.project_status in Project.ProjectStatus.get_archived_project_statuses():
            raise serializers.ValidationError({"archived_project": _("Cannot change this project bearer anymore.")})
        return data


# TODO : delete
class ProjectStatusSerializer(serializers.ModelSerializer):
    """Serializer for status field."""
    project_status = serializers.ChoiceField(choices=Project.ProjectStatus.choices, required=True)

    class Meta:
        model = Project
        fields = ["project_status", "processing_date"]
        read_only_fields = ["processing_date"]

    def validate(self, data):
        request = self.context.get("request")
        project = self.instance

        old_project_status = project.project_status
        new_project_status = data["project_status"]

        # Cannot update project status if no commission to apply to
        if not project.commission:
            raise serializers.ValidationError({"no_commission": _("A project must be linked to a commission to update its status.")})

        # Must be updating to an authorized project status depending on user role
        authorized_statuses = []
        if request.user.has_perm("projects.change_project_as_bearer"):
            # Only if commission edition_date is not in the past for bearer for some statuses
            if not project.can_still_be_edited_by_bearer():
                raise serializers.ValidationError({"past_edition_date": _("Edition date for this commission is gone.")})
            # Only if commission submission_date is not in the past for bearer for some statuses
            if not project.can_still_be_submitted_by_bearer():
                raise serializers.ValidationError({"past_submission_date": _("Submission date for this commission is gone.")})
            authorized_statuses += Project.ProjectStatus.get_bearer_project_statuses()
        if request.user.has_perm("projects.change_project_as_validator"):
            authorized_statuses += Project.ProjectStatus.get_validator_project_statuses()
        if new_project_status not in authorized_statuses:
            raise serializers.ValidationError({"forbidden_status": _("Choosing this status is not allowed.")})

        # Cannot change status for an archived project
        if old_project_status in Project.ProjectStatus.get_archived_project_statuses():
            raise serializers.ValidationError({"archived_project": _("Cannot change this project status anymore.")})

        # Check project status transition consistency
        if not project.can_transition_to_status(new_project_status):
            raise serializers.ValidationError({"status_inconsistency": _("Transition this project status to the one selected is not allowed.")})

        # Check if all requested documents were submitted to allow project status update
        if new_project_status in Project.ProjectStatus.get_bearer_project_statuses():
            if missing_documents_names := get_missing_documents_names(project, new_project_status):
                raise serializers.ValidationError({"missing_documents": _(f"Missing documents : {missing_documents_names}.")})

            # Setting up processing_date when new status need to
            if new_project_status in Project.ProjectStatus.get_email_project_processing_project_statuses():
                data["processing_date"] = timezone.now()

        return data

    def update(self, instance, validated_data):
        new_project_status = validated_data.get("project_status")
        # Giving project a manual identifier if needed
        if new_project_status in Project.ProjectStatus.get_identifier_project_statuses():
            instance.apply_manual_identifier()
        instance = super().update(instance, validated_data)
        # Mail sending to designated managers
        if new_project_status:
            send_project_status_update_notification(self.context.get("request"), instance)

        return instance


class ProjectPostponeSerializer(serializers.Serializer):
    """Serializer for project commission postpone"""
    new_commission_id = serializers.PrimaryKeyRelatedField(queryset=Commission.objects.all(), allow_null=False, required=True)
    comment = serializers.CharField(allow_blank=False, trim_whitespace=True, required=True)

    def validate(self, data):
        project = self.instance
        eligible_commissions_ids = Commission.objects.allowing_project_postpone(project_id=project.pk).values_list("id", flat=True)
        if data["new_commission_id"].pk not in eligible_commissions_ids:
            raise serializers.ValidationError({
                "commission_not_eligible": _("The selected commission is not eligible for this project postpone.")}
            )
        return data

    def update(self, instance, validated_data):
        new_commission = validated_data["new_commission_id"]
        request = self.context["request"]

        # Updating ProjectCommissionFund links
        with transaction.atomic():
            # Create mandatory comment
            ProjectComment.objects.create(
                text=validated_data["comment"],
                is_visible=True,
                user=request.user,
                project=instance
            )

            # Mapping funds with CommissionFund ids of the new commission
            new_commission_funds_map = {
                cf.fund_id: cf.id
                for cf in CommissionFund.objects.filter(commission=new_commission)
            }

            # For each existing PCF object, update CommissionFund id based on previous mapped funds and project funds
            project_commission_funds = ProjectCommissionFund.objects.filter(project=instance)
            for pcf in project_commission_funds:
                fund = pcf.commission_fund.fund
                new_cf_id = new_commission_funds_map.get(fund.id)
                if new_cf_id != pcf.commission_fund_id:
                    pcf.commission_fund_id = new_cf_id
                    pcf.save()
                    pcf.refresh_from_db()
                    send_pcf_notification_mail_with_attachments(request=request, pcf=pcf, notification_type="POSTPONE")

        return instance
