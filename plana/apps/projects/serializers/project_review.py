"""Serializers describing fields used on project reviews."""

from django.db import transaction
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from plana.apps.associations.serializers.association import AssociationMandatoryDataSerializer
from plana.apps.commissions.serializers.commission import CommissionMinimalDataSerializer
from plana.apps.projects.models import ProjectComment
from plana.apps.projects.models.project import Project
from plana.apps.projects.notifications import send_project_status_update_notification
from plana.apps.users.serializers.association_user import AssociationUserSerializer
from plana.apps.users.serializers.user import UserNameSerializer


class ProjectReviewSerializer(serializers.ModelSerializer):
    """Main review serializer."""

    commissions = CommissionMinimalDataSerializer(many=True, read_only=True)
    association = AssociationMandatoryDataSerializer(read_only=True)
    user = UserNameSerializer(read_only=True)
    association_user = AssociationUserSerializer(read_only=True)

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "planned_start_date",
            "planned_end_date",
            "planned_location",
            "user",
            "association",
            "association_user",
            "commissions",
            "outcome",
            "income",
            "real_start_date",
            "real_end_date",
            "real_location",
            "review",
            "impact_students",
            "description",
            "difficulties",
            "improvements",
            "creation_date",
            "edition_date",
        ]


class ProjectReviewUpdateSerializer(serializers.ModelSerializer):
    """Main review serializer for update."""

    commissions = CommissionMinimalDataSerializer(many=True, read_only=True)

    class Meta:
        model = Project
        fields = [
            "commissions",
            "outcome",
            "income",
            "real_start_date",
            "real_end_date",
            "real_location",
            "review",
            "impact_students",
            "description",
            "difficulties",
            "improvements",
        ]

    def validate(self, data):
        # Base permissions
        request = self.context["request"]
        if self.instance.project_status in Project.ProjectStatus.get_archived_project_statuses():
            raise serializers.ValidationError({"project_archived": _("Cannot update a finished project.")})

        if (
            request.user.has_perm("projects.change_project_as_validator")
            and self.instance.project_status in Project.ProjectStatus.get_review_needed_project_statuses()
        ):
            raise serializers.ValidationError({"unauthorized_validator_status": _("Not authorized to edit a draft project.")})

        if (
            not request.user.has_perm("projects.change_project_as_validator")
            and self.instance.project_status not in Project.ProjectStatus.get_review_needed_project_statuses()
        ):
            raise serializers.ValidationError({"unauthorized_bearer_status": _("Project is not a draft that can be edited.")})

        # Base data rules
        real_start_date = data.get("real_start_date") or self.instance.real_start_date
        real_end_date = data.get("real_end_date") or self.instance.real_end_date
        if real_start_date and real_end_date and real_start_date > real_end_date:
            raise serializers.ValidationError({"dates_inconsistency": _("Can't set real start date after planned end date.")})

        return data


class ProjectReviewSubmitSerializer(serializers.ModelSerializer):
    """Serializer for project review submit workflow step transition"""

    class Meta:
        model = Project
        fields = []

    def validate(self, data):
        super_data = super().validate(data)
        project = self.instance
        if project.project_status not in Project.ProjectStatus.get_review_needed_project_statuses():
            raise serializers.ValidationError({"current_status": _("Cannot submit this project review with its current status.")})

        super_data["project_status"] = Project.ProjectStatus.PROJECT_REVIEW_PROCESSING
        return super_data

    def update(self, instance, validated_data):
        request = self.context["request"]
        project = super().update(instance, validated_data)
        send_project_status_update_notification(request=request, project_obj=project)
        return project


class ProjectReviewReturnSerializer(serializers.ModelSerializer):
    """Serializer for project review return workflow step transition, needs a mandatory comment"""
    comment = serializers.CharField(allow_blank=False, trim_whitespace=True, required=True)

    class Meta:
        model = Project
        fields = ["comment"]

    def validate(self, data):
        super_data = super().validate(data)
        project = self.instance
        if project.project_status != Project.ProjectStatus.PROJECT_REVIEW_PROCESSING:
            raise serializers.ValidationError({"current_status": _("Cannot return this project review with its current status.")})
        super_data["project_status"] = Project.ProjectStatus.PROJECT_REVIEW_DRAFT_PROCESSED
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
                lambda: send_project_status_update_notification(request=request, project_obj=project)
            )
        return project


class ProjectReviewRetakeSerializer(serializers.ModelSerializer):
    """Serializer for project review retake workflow step transition"""

    class Meta:
        model = Project
        fields = []

    def validate(self, data):
        super_data = super().validate(data)
        project = self.instance
        if project.project_status not in Project.ProjectStatus.get_review_needed_project_statuses():
            raise serializers.ValidationError({"current_status": _("Cannot retake this project review with its current status.")})
        super_data["project_status"] = Project.ProjectStatus.PROJECT_REVIEW_PROCESSING
        return super_data
