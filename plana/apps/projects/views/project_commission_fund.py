"""Views linked to project commission funds links."""

import datetime

from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from drf_spectacular.utils import extend_schema
from rest_framework import generics, response, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import DjangoModelPermissions, IsAuthenticated

from plana.apps.associations.models.association import Association
from plana.apps.commissions.models import Commission, CommissionFund, Fund
from plana.apps.institutions.models.institution import Institution
from plana.apps.projects.models.project import Project
from plana.apps.projects.models.project_commission_fund import ProjectCommissionFund
from plana.apps.projects.serializers.project_commission_fund import (
    ProjectCommissionFundDataSerializer,
    ProjectCommissionFundSerializer,
    ProjectCommissionFundAllocationSerializer, ProjectCommissionFundRejectionSerializer,
    ProjectCommissionFundValidationSerializer, ProjectCommissionFundReviewValidationSerializer,
    ProjectCommissionFundReviewReturnSerializer,
)
from ..filters import ProjectCommissionFundFilter

from plana.decorators import capture_queries
from ..permissions import CanAccessOrEditProjectPermission, ManageWorkflowProjectPermission


@extend_schema(
    tags=["projects/commission_funds"],
)
@method_decorator(capture_queries(), name='dispatch')
class ProjectCommissionFundListCreate(generics.ListCreateAPIView):
    """/projects/commission_funds route."""

    permission_classes = [IsAuthenticated, DjangoModelPermissions]
    queryset = ProjectCommissionFund.objects.all()
    serializer_class = ProjectCommissionFundSerializer
    filterset_class = ProjectCommissionFundFilter

    def get_queryset(self):
        request = self.request
        queryset = super().get_queryset()

        if not request.user.has_perm("projects.view_projectcommissionfund_any_fund"):
            managed_funds = request.user.get_user_managed_funds()
            if managed_funds.exists():
                user_funds_ids = managed_funds
            else:
                user_funds_ids = request.user.get_user_funds()
        else:
            user_funds_ids = Fund.objects.all().values_list("id")
        if not request.user.has_perm("projects.view_projectcommissionfund_any_institution"):
            user_institutions_ids = request.user.get_user_managed_institutions()
        else:
            user_institutions_ids = Institution.objects.all().values_list("id")

        if not request.user.has_perm("projects.view_projectcommissionfund_any_fund") or not request.user.has_perm(
            "projects.view_projectcommissionfund_any_institution"
        ):
            user_associations_ids = request.user.get_user_associations()
            user_projects_ids = Project.visible_objects.filter(
                models.Q(user_id=request.user.pk) | models.Q(association_id__in=user_associations_ids)
            ).values_list("id")

            queryset = queryset.filter(
                models.Q(project_id__in=user_projects_ids)
                | models.Q(commission_fund__fund__id__in=user_funds_ids.values_list("id"))
                | models.Q(
                    project__in=(
                        Project.visible_objects.filter(
                            association__institution_id__in=user_institutions_ids.values_list("id"))
                    )
                )
            )
        return queryset

    @extend_schema(
        responses={
            status.HTTP_201_CREATED: ProjectCommissionFundSerializer,
            status.HTTP_400_BAD_REQUEST: None,
            status.HTTP_401_UNAUTHORIZED: None,
            status.HTTP_403_FORBIDDEN: None,
            status.HTTP_404_NOT_FOUND: None,
        },
        tags=["projects/commission_funds"],
    )
    def post(self, request, *args, **kwargs):
        """Create a link between a project and a commission fund object."""
        try:
            project = Project.visible_objects.get(id=request.data["project"])
            commission_fund = CommissionFund.objects.get(id=request.data["commission_fund"])
            fund = Fund.objects.get(id=commission_fund.fund_id)
        except ObjectDoesNotExist:
            return response.Response(
                {"error": _("Project or commission date does not exist.")},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not request.user.can_edit_project(project):
            return response.Response(
                {"error": _("Not allowed to update this project.")},
                status=status.HTTP_403_FORBIDDEN,
            )

        validator_fields = [
            "amount_earned",
            "is_validated_by_admin",
        ]
        if not request.user.has_perm("projects.change_projectcommissionfund_as_validator"):
            for validator_field in validator_fields:
                if validator_field in request.data and request.data[validator_field] is not None:
                    return response.Response(
                        {"error": _("Not allowed to update validator fields for this project's commission fund.")},
                        status=status.HTTP_403_FORBIDDEN,
                    )

        if fund.is_site and (
            project.user_id is not None
            or (
                project.association_id is not None
                and not Association.objects.get(id=project.association_id).is_site
            )
        ):
            return response.Response(
                {"error": _("Not allowed to submit a project to this commission.")},
                status=status.HTTP_403_FORBIDDEN,
            )

        commission = Commission.objects.get(id=commission_fund.commission_id)

        if commission.submission_date < datetime.date.today():
            return response.Response(
                {"error": _("Submission date for this commission is gone.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not commission.is_open_to_projects:
            return response.Response(
                {"error": _("This commission is not accepting submissions for now.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        pcf = ProjectCommissionFund.objects.filter(
            project_id=request.data["project"],
            commission_fund_id=request.data["commission_fund"],
        )
        if pcf.exists():
            return response.Response(
                {"error": _("This project is already submitted to this commission fund.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        commission_funds = CommissionFund.objects.filter(projectcommissionfund__project=project)
        for commission_fund in commission_funds:
            if commission_fund.commission_id != commission.id:
                return response.Response(
                    {"error": _("Cannot submit a project to multiple commissions.")},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        project.edition_date = datetime.date.today()
        project.save()

        return super().create(request, *args, **kwargs)


class ProjectCommissionFundRetrieve(generics.RetrieveAPIView):
    """/projects/{project_id}/commission_funds route."""

    permission_classes = [IsAuthenticated, DjangoModelPermissions]
    queryset = ProjectCommissionFund.objects.all()
    serializer_class = ProjectCommissionFundSerializer

    @extend_schema(
        responses={
            status.HTTP_200_OK: ProjectCommissionFundSerializer,
            status.HTTP_401_UNAUTHORIZED: None,
            status.HTTP_403_FORBIDDEN: None,
            status.HTTP_404_NOT_FOUND: None,
        },
        tags=["projects/commission_funds"],
    )
    def get(self, request, *args, **kwargs):
        """Retrieve all commission dates linked to a project."""
        project = get_object_or_404(Project.visible_objects, id=kwargs["project_id"])

        if (
            not request.user.has_perm("projects.view_projectcommissionfund_any_fund")
            and not request.user.has_perm("projects.view_projectcommissionfund_any_institution")
            and not request.user.can_access_project(project)
        ):
            return response.Response(
                {"error": _("Not allowed to retrieve this project commission funds.")},
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = self.serializer_class(self.queryset.filter(project_id=kwargs["project_id"]), many=True)
        return response.Response(serializer.data)


@extend_schema(tags=["projects/commission_funds"])
class ProjectCommissionFundUpdateDestroy(generics.RetrieveUpdateDestroyAPIView):
    """/projects/{project_id}/commission_funds/{commission_fund_id} route."""

    permission_classes = [IsAuthenticated, DjangoModelPermissions, CanAccessOrEditProjectPermission]
    queryset = ProjectCommissionFund.objects.all()
    serializer_class = ProjectCommissionFundDataSerializer
    http_method_names = ["patch", "delete"]

    def get_object(self):
        pcf = get_object_or_404(
            self.get_queryset(),
            project__in=Project.visible_objects.all(),
            project_id=self.kwargs["project_id"],
            commission_fund_id=self.kwargs["commission_fund_id"],
        )
        self.check_object_permissions(self.request, pcf)
        return pcf

    def perform_destroy(self, instance):
        project = instance.project
        project.edition_date = datetime.date.today()
        project.save()
        return super().perform_destroy(instance)


# TODO : unittests
@extend_schema(tags=["projects/commission_funds"])
class ProjectCommissionFundWorkflowViewSet(viewsets.GenericViewSet):
    """
    /projects/{project_id}/commission_funds/{commission_fund_id} routes
    for dedicated workflow actions for projectcommissionfunds.
    """
    permission_classes = [IsAuthenticated, ManageWorkflowProjectPermission]
    http_method_names = ["post"]
    queryset = ProjectCommissionFund.objects.all()

    def get_serializer_class(self):
        if self.action == "validate":
            return ProjectCommissionFundValidationSerializer
        if self.action == "reject":
            return ProjectCommissionFundRejectionSerializer
        if self.action == "allocate":
            return ProjectCommissionFundAllocationSerializer
        if self.action == "review_validate":
            return ProjectCommissionFundReviewValidationSerializer
        if self.action == "review_return":
            return ProjectCommissionFundReviewReturnSerializer

    def get_object(self):
        pcf = get_object_or_404(
            self.get_queryset(),
            project__in=Project.visible_objects.all(),
            project_id=self.kwargs["project_id"],
            commission_fund_id=self.kwargs["commission_fund_id"],
        )
        self.check_object_permissions(self.request, pcf)
        return pcf

    def _handle_pcf_action(self, request):
        pcf = self.get_object()
        serializer = self.get_serializer(instance=pcf, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return response.Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="validate")
    def validate(self, request, *args, **kwargs):
        """
        Dedicated action to validate a project commission fund by a manager
        A comment can be given, visible or not for project owner
        A notification email is sent if needed : project becomes validated and/or for new comment created
        """
        return self._handle_pcf_action(request)

    @action(detail=False, methods=["post"], url_path="reject")
    def reject(self, request, *args, **kwargs):
        """
        Dedicated action to reject a project commission fund by a manager
        A comment is mandatory and visible for project owner
        A notification email is sent : if project becomes validated/rejected and for the new comment created
        """
        return self._handle_pcf_action(request)

    @action(detail=False, methods=["post"], url_path="allocate")
    def allocate(self, request, *args, **kwargs):
        """
        Dedicated action to allocate funds to a project by a manager
        A comment is mandatory and a notification email is sent to inform the project owner of the decision made
        """
        return self._handle_pcf_action(request)

    @action(detail=False, methods=["post"], url_path="review/validate")
    def review_validate(self, request, *args, **kwargs):
        """
        Dedicated action to validate a project review by a manager
        A comment can be given, visible or not for project owner
        A notification email is sent if needed : project review becomes validated and/or for new comment created
        """
        return self._handle_pcf_action(request)

    @action(detail=False, methods=["post"], url_path="review/return")
    def review_return(self, request, *args, **kwargs):
        """
        Dedicated action to return a project review by a manager
        A comment is mandatory and visible for project owner
        A notification email is sent for the new comment created
        """
        return self._handle_pcf_action(request)
