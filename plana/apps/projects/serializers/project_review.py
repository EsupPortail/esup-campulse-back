"""Serializers describing fields used on project reviews."""

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from plana.apps.associations.serializers.association import AssociationMandatoryDataSerializer
from plana.apps.commissions.serializers.commission import CommissionMinimalDataSerializer
from plana.apps.projects.models.project import Project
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
