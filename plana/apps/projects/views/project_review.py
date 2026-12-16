"""Views directly linked to project reviews."""

from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics
from rest_framework.permissions import DjangoModelPermissions, IsAuthenticated

from plana.apps.projects.models.project import Project
from plana.apps.projects.permissions import CanAccessOrEditProjectPermission
from plana.apps.projects.serializers.project_review import (
    ProjectReviewSerializer,
    ProjectReviewUpdateSerializer,
)


@extend_schema_view(
    get=extend_schema(tags=["projects/review"]),
    patch=extend_schema(tags=["projects/review"])
)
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
