"""Views directly linked to projects."""

from django.db import models, transaction
from django.utils.translation import gettext_lazy as _
from django_filters import rest_framework as drf_filters
from drf_spectacular.utils import extend_schema
from rest_framework import filters, generics, response, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import DjangoModelPermissions, IsAuthenticated
from rest_framework.response import Response

from plana.apps.commissions.models import Fund, CommissionFund
from plana.apps.institutions.models.institution import Institution
from plana.apps.projects.models.project import Project
from plana.apps.projects.models.project_commission_fund import ProjectCommissionFund
from plana.apps.projects.serializers.project import (
    ProjectPartialDataSerializer,
    ProjectSerializer,
    ProjectCreateSerializer,
    ProjectStatusSerializer,
    ProjectUpdateSerializer, ProjectPostponeSerializer, ProjectWorkflowSerializer, BaseProjectWorkflowSerializer,
    ProjectSubmitSerializer,
)
from plana.pagination import BasePageNumberPagination
from ..filters import ProjectFilter

from ..permissions import ProjectUpdatePermission, CanAccessOrEditProjectPermission, \
    SubmitProjectPermission, ManageWorkflowProjectPermission
from ..notifications import send_pcf_notification_mail_with_attachments
from ..utils import apply_project_workflow_transition

DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


class ProjectListCreate(generics.ListCreateAPIView):
    """/projects/ route."""

    queryset = Project.objects.all()
    filter_backends = [filters.SearchFilter, drf_filters.DjangoFilterBackend]
    filterset_class = ProjectFilter
    permission_classes = [IsAuthenticated, DjangoModelPermissions]
    pagination_class = BasePageNumberPagination
    search_fields = [
        "name__nospaces__unaccent",
        "creation_date__year",
        "manual_identifier",
        "user_id",
        "association_id",
        "commission_dates",
    ]

    def get_queryset(self):
        request = self.request
        queryset = Project.visible_objects.all().select_related("association", "user", "association_user").annotate_projects_data()

        if not request.user.has_perm("projects.view_project_any_fund"):
            managed_funds = request.user.get_user_managed_funds()
            if managed_funds.exists():
                user_funds_ids = managed_funds
            else:
                user_funds_ids = request.user.get_user_funds()
        else:
            user_funds_ids = Fund.objects.all().values_list("id")

        if not request.user.has_perm("projects.view_project_any_institution"):
            user_institutions_ids = request.user.get_user_managed_institutions()
        else:
            user_institutions_ids = Institution.objects.all().values_list("id")

        if not request.user.has_perm("projects.view_project_any_fund") or not request.user.has_perm(
            "projects.view_project_any_institution"
        ):
            user_associations_ids = request.user.get_user_associations()
            user_projects_ids = Project.visible_objects.filter(
                models.Q(user_id=request.user.pk) | models.Q(association_id__in=user_associations_ids)
            ).values_list("id")
            if not request.user.has_perm("projects.view_project_any_status"):
                queryset = queryset.filter(
                    models.Q(id__in=user_projects_ids)
                    | models.Q(
                        projectcommissionfund__commission_fund__fund_id__in=user_funds_ids,
                        project_status__in=Project.ProjectStatus.get_commissionnable_project_statuses(),
                    )
                    | models.Q(association__institution_id__in=user_institutions_ids)
                )
            else:
                queryset = queryset.filter(
                    models.Q(id__in=user_projects_ids)
                    | models.Q(projectcommissionfund__commission_fund__fund_id__in=user_funds_ids)
                    | models.Q(association__institution_id__in=user_institutions_ids)
                )

        queryset = queryset.prefetch_related(
            models.Prefetch(
                'projectcommissionfund_set',
                queryset=ProjectCommissionFund.objects.select_related(
                    'commission_fund__commission',
                    'commission_fund__fund'
                )
            )
        ).distinct()

        # FIXME : temporary solution to exclude draft projects for managers
        if request.user.is_staff:
            return queryset.exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).order_by_project_statuses_manage()

        return queryset.order_by("edition_date")

    def get_serializer_class(self):
        if self.request.method == "POST":
            self.serializer_class = ProjectCreateSerializer
        else:
            self.serializer_class = ProjectPartialDataSerializer
        return super().get_serializer_class()

    @extend_schema(
        responses={
            status.HTTP_201_CREATED: ProjectSerializer,
        }
    )
    def post(self, request, *args, **kwargs):
        """Create a new project."""
        write_serializer = self.get_serializer(data=request.data)
        write_serializer.is_valid(raise_exception=True)

        # Returns Project with details about linked objects
        project_instance = write_serializer.save()
        annotated_project = Project.objects.annotate_bearer_counts().get(pk=project_instance.pk)
        read_serializer = ProjectSerializer(annotated_project, context=self.get_serializer_context())
        return response.Response(read_serializer.data, status=status.HTTP_201_CREATED)


# TODO : unittests
class ProjectStatusWorkflowViewSet(viewsets.GenericViewSet):
    """/projects/{id} routes dediacted to workflow actions for projects"""
    permission_classes = [IsAuthenticated, DjangoModelPermissions]
    http_method_names = ["post"]
    queryset = Project.objects.all()
    serializer_class = ProjectWorkflowSerializer

    def get_queryset(self):
        return (
            Project.visible_objects.all()
            .annotate_bearer_counts()
            .annotate_projects_data()
            .select_related("association", "user", "association_user")
            .prefetch_related("projectcommissionfund_set")
        )

    def get_permissions(self):
        if self.action in ["validate", "reject", "return_project", "retake_project"]:
            return [IsAuthenticated, DjangoModelPermissions, ManageWorkflowProjectPermission]
        elif self.action == "submit":
            return [IsAuthenticated, DjangoModelPermissions, SubmitProjectPermission]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action in ["validate", "retake_project"]:
            return BaseProjectWorkflowSerializer
        if self.action == "submit":
            return ProjectSubmitSerializer
        return ProjectWorkflowSerializer

    def _handle_status_action(self, request, new_status: str, needs_id=False):
        project = self.get_object()
        serializer = self.get_serializer(
            instance=project,
            data=request.data,
            context={**self.get_serializer_context(), "new_status": new_status},
        )
        serializer.is_valid(raise_exception=True)

        apply_project_workflow_transition(
            request=request,
            project_obj=project,
            new_status=new_status,
            comment=serializer.validated_data.get("comment", None),
            needs_id=needs_id
        )

        return response.Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, *args, **kwargs):
        """
        Dedicated action to submit a project as a bearer, so it can get validated by a manager
        A notification email is sent
        """
        return self._handle_status_action(request, new_status=Project.ProjectStatus.PROJECT_PROCESSING, needs_id=True)

    @action(detail=True, methods=["post"], url_path="validate")
    def validate(self, request, *args, **kwargs):
        """
        Dedicated action to validate a project, so it can get funds attributions
        A notification email is sent
        """
        return self._handle_status_action(request, new_status=Project.ProjectStatus.PROJECT_VALIDATED)

    @action(detail=True, methods=["post"], url_path="reject")
    def reject(self, request, *args, **kwargs):
        """
        Dedicated action to reject a project, so it will never get funds attributions
        A comment is mandatory and a notification email is sent
        """
        return self._handle_status_action(request, new_status=Project.ProjectStatus.PROJECT_REJECTED)

    @action(detail=True, methods=["post"], url_path="return")
    def return_project(self, request, *args, **kwargs):
        """
        Dedicated action to return a project to its bearer, so it can get its data updated
        A comment is mandatory and a notification email is sent
        """
        return self._handle_status_action(request, new_status=Project.ProjectStatus.PROJECT_DRAFT_PROCESSED)

    @action(detail=True, methods=["post"], url_path="retake")
    def retake_project(self, request, *args, **kwargs):
        """
        Dedicated action to retake a project as manager, so it can get its data updated by himself
        No notification email nor comment is sent
        """
        new_status = Project.ProjectStatus.PROJECT_PROCESSING
        project = self.get_object()
        serializer = self.get_serializer(
            instance=project,
            data=request.data,
            context={**self.get_serializer_context(), "new_status": new_status},
        )
        serializer.is_valid(raise_exception=True)

        # Save new status
        project.project_status = new_status
        project.save(update_fields=["project_status"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectRetrieveUpdateDestroy(generics.RetrieveUpdateDestroyAPIView):
    """/projects/{id} route."""
    permission_classes = [IsAuthenticated, DjangoModelPermissions, CanAccessOrEditProjectPermission]
    http_method_names = ["get", "patch", "delete"]
    queryset = Project.objects.all()

    def get_queryset(self):
        return (
            Project.visible_objects.all()
            .annotate_bearer_counts()
            .annotate_projects_data()
            .select_related("association", "user", "association_user")
            .prefetch_related("projectcommissionfund_set")
        )

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return ProjectUpdateSerializer
        return ProjectSerializer

    @extend_schema(responses={status.HTTP_200_OK: ProjectSerializer})
    def get(self, request, *args, **kwargs):
        """Retrieve a project with all its details."""
        project = self.get_object()

        if (
            not request.user.has_perm("projects.view_project_any_fund")
            and not request.user.has_perm("projects.view_project_any_institution")
            and not request.user.can_access_project(project)
        ):
            return response.Response(
                {"error": _("Not allowed to retrieve this project.")},
                status=status.HTTP_403_FORBIDDEN,
            )

        if (
            not request.user.has_perm("projects.view_project_any_status")
            and (
                (project.association_id is not None and not request.user.is_in_association(project.association_id))
                or (project.user_id is not None and request.user.pk != project.user_id)
            )
            and project.project_status not in Project.ProjectStatus.get_commissionnable_project_statuses()
        ):
            return response.Response(
                {"error": _("Not allowed to retrieve this project.")},
                status=status.HTTP_403_FORBIDDEN,
            )

        return self.retrieve(request, *args, **kwargs)

    @extend_schema(responses={status.HTTP_200_OK: ProjectSerializer})
    def patch(self, request, *args, **kwargs):
        """Update project details."""
        project = self.get_object()
        write_serializer = self.get_serializer(instance=project, data=request.data, partial=True)
        write_serializer.is_valid(raise_exception=True)

        # Returns Project with details about linked objects
        project_instance = write_serializer.save()
        read_serializer = ProjectSerializer(project_instance, context=self.get_serializer_context())
        return response.Response(read_serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, *args, **kwargs):
        """Destroys a project."""
        project = self.get_object()

        if not request.user.can_edit_project(project):
            return response.Response(
                {"error": _("Not allowed to delete this project.")},
                status=status.HTTP_403_FORBIDDEN,
            )

        if project.project_status not in Project.ProjectStatus.get_unfinished_project_statuses():
            return response.Response(
                {"error": _("Cannot delete a non-draft project.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return self.destroy(request, *args, **kwargs)


class ProjectStatusUpdate(generics.UpdateAPIView):
    """/projects/{id}/status route."""
    serializer_class = ProjectStatusSerializer
    permission_classes = [IsAuthenticated, DjangoModelPermissions, CanAccessOrEditProjectPermission]
    queryset = Project.objects.all()
    http_method_names = ["patch"]

    def get_queryset(self):
        return Project.visible_objects.all()


class ProjectCommissionPostponeView(generics.GenericAPIView):
    """Custom view to postpone a Project to another Commission while keeping its funds data"""
    queryset = Project.objects.all()
    serializer_class = ProjectPostponeSerializer
    permission_classes = [IsAuthenticated, DjangoModelPermissions, ProjectUpdatePermission]
    http_method_names = ["patch"]
    lookup_url_kwarg = "project_id"

    def get_queryset(self):
        return Project.visible_objects.all()

    def patch(self, request, *args, **kwargs):
        project = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_commission = serializer.validated_data["new_commission_id"]

        # Updating ProjectCommissionFund links
        with transaction.atomic():
            # Mapping funds with CommissionFund ids of the new commission
            new_commission_funds_map = {
                cf.fund_id: cf.id
                for cf in CommissionFund.objects.filter(commission=new_commission)
            }

            # For each existing PCF object, update CommissionFund id based on previous mapped funds and project funds
            project_commission_funds = ProjectCommissionFund.objects.filter(project=project)
            for pcf in project_commission_funds:
                fund = pcf.commission_fund.fund
                new_cf_id = new_commission_funds_map.get(fund.id)
                if new_cf_id != pcf.commission_fund_id:
                    pcf.commission_fund_id = new_cf_id
                    pcf.save()
                    pcf.refresh_from_db()
                    send_pcf_notification_mail_with_attachments(request=request, pcf=pcf, notification_type="POSTPONE")

        return Response(
            {"success": _("Project successfully postponed to the new commission.")},
            status=status.HTTP_200_OK
        )
