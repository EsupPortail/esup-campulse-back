"""Views directly linked to project reviews."""

from drf_spectacular.utils import extend_schema
from rest_framework import generics, response, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import DjangoModelPermissions, IsAuthenticated

from plana.apps.projects.models.project import Project
from plana.apps.projects.permissions import CanAccessOrEditProjectPermission, ManageWorkflowProjectPermission, \
    SubmitProjectPermission
from plana.apps.projects.serializers.project_review import (
    ProjectReviewSerializer,
    ProjectReviewUpdateSerializer, ProjectReviewRetakeSerializer, ProjectReviewReturnSerializer,
    ProjectReviewSubmitSerializer,
)


@extend_schema(tags=["projects/review"])
class ProjectReviewRetrieveUpdate(generics.RetrieveUpdateAPIView):
    """/projects/{id}/review route."""
    permission_classes = [IsAuthenticated, DjangoModelPermissions, CanAccessOrEditProjectPermission]
    http_method_names = ["get", "patch"]
    queryset = Project.visible_objects.all()

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            self.serializer_class = ProjectReviewUpdateSerializer
        else:
            self.serializer_class = ProjectReviewSerializer
        return super().get_serializer_class()


# TODO : unittests
@extend_schema(tags=["projects/review"])
class ProjectReviewWorkflowViewSet(viewsets.GenericViewSet):
    """/projects/{id}/review routes dedicated to workflow actions for projects reviews"""
    permission_classes = [IsAuthenticated, DjangoModelPermissions]
    http_method_names = ["post"]
    queryset = Project.objects.all()

    def get_queryset(self):
        return (
            Project.visible_objects.all()
            .select_related("association", "user", "association_user")
            .prefetch_related("projectcommissionfund_set")
        )

    def get_permissions(self):
        if self.action in ["return_project_review", "retake_project_review"]:
            return [IsAuthenticated(), ManageWorkflowProjectPermission()]
        elif self.action in "submit":
            return [IsAuthenticated(), DjangoModelPermissions(), SubmitProjectPermission()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.action == "retake_project_review":
            return ProjectReviewRetakeSerializer
        if self.action == "submit":
            return ProjectReviewSubmitSerializer
        if self.action == "return_project_review":
            return ProjectReviewReturnSerializer

    def _handle_status_action(self, request):
        project = self.get_object()
        serializer = self.get_serializer(instance=project, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return response.Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="submit")
    def submit(self, request, *args, **kwargs):
        """
        Dedicated action to submit a project review as a bearer, so it can get validated by a manager
        A notification email is sent
        """
        return self._handle_status_action(request)

    @action(detail=True, methods=["post"], url_path="return")
    def return_project_review(self, request, *args, **kwargs):
        """
        Dedicated action to return a project review to its bearer, so it can get its data updated
        A comment is mandatory and a notification email is sent
        """
        return self._handle_status_action(request)

    @action(detail=True, methods=["post"], url_path="retake")
    def retake_project_review(self, request, *args, **kwargs):
        """
        Dedicated action to retake a project review as manager, so it can get its data updated by himself
        No notification email nor comment is sent
        """
        return self._handle_status_action(request)
