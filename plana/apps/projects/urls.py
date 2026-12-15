"""List of URLs directly linked to operations that can be done on projects."""

from django.urls import path

from .views.category import CategoryList
from .views.project import (
    ProjectCommissionPostponeView,
    ProjectListCreate,
    ProjectRetrieveUpdateDestroy,
    ProjectStatusUpdate, ProjectStatusWorkflowViewSet, ProjectManageList,
)
from .views.project_category import (
    ProjectCategoryDestroy,
    ProjectCategoryListCreate,
    ProjectCategoryRetrieve,
)
from .views.project_comment import ProjectCommentListCreate, ProjectCommentUpdateDestroy
from .views.project_commission_fund import (
    ProjectCommissionFundListCreate,
    ProjectCommissionFundRetrieve,
    ProjectCommissionFundUpdateDestroy, ProjectCommissionFundWorkflowViewSet,
)
from .views.project_export import ProjectDataExport, ProjectReviewDataExport
from .views.project_review import ProjectReviewRetrieveUpdate

urlpatterns = [
    path("", ProjectListCreate.as_view(), name="project_list_create"),
    path("manage", ProjectManageList.as_view(), name="project_manage_list"),
    path(
        "<int:pk>",
        ProjectRetrieveUpdateDestroy.as_view(),
        name="project_retrieve_update_destroy",
    ),
    path("<int:pk>/pdf_export", ProjectDataExport.as_view(), name="project_data_export"),
    path(
        "<int:pk>/review",
        ProjectReviewRetrieveUpdate.as_view(),
        name="project_review_retrieve_update",
    ),
    path(
        "<int:pk>/review/pdf_export",
        ProjectReviewDataExport.as_view(),
        name="project_review_data_export",
    ),
    path("<int:pk>/status", ProjectStatusUpdate.as_view(), name="project_status_update"),
    path(
        "categories",
        ProjectCategoryListCreate.as_view(),
        name="project_category_list_create",
    ),
    path(
        "<int:project_id>/categories",
        ProjectCategoryRetrieve.as_view(),
        name="project_category_retrieve",
    ),
    path(
        "<int:project_id>/categories/<int:category_id>",
        ProjectCategoryDestroy.as_view(),
        name="project_category_destroy",
    ),
    path("categories/names", CategoryList.as_view(), name="category_list"),
    path("<int:project_id>/comments", ProjectCommentListCreate.as_view(), name="project_comment_list_create"),
    path(
        "<int:project_id>/comments/<int:pk>",
        ProjectCommentUpdateDestroy.as_view(),
        name="project_comment_update_destroy",
    ),
    path(
        "commission_funds",
        ProjectCommissionFundListCreate.as_view(),
        name="project_commission_fund_list_create",
    ),
    path(
        "<int:project_id>/commission_funds",
        ProjectCommissionFundRetrieve.as_view(),
        name="project_commission_fund_retrieve",
    ),
    path(
        "<int:project_id>/commission_funds/<int:commission_fund_id>",
        ProjectCommissionFundUpdateDestroy.as_view(),
        name="project_commission_fund_update_destroy",
    ),
    path(
        "<int:project_id>/postpone",
        ProjectCommissionPostponeView.as_view(),
        name="project_commission_postpone_view",
    ),
]

# Workflow actions
workflow_actions = [
    ("submit", "submit"),
    ("transfer", "transfer"),
    ("return", "return_project"),
    ("retake", "retake_project"),
]

urlpatterns += [
    path(
        f"<int:pk>/{url_suffix}",
        ProjectStatusWorkflowViewSet.as_view({"post": action_name}),
        name=f"project_workflow_{action_name}",
    )
    for url_suffix, action_name in workflow_actions
]


pcf_actions = [
    ("validate", "validate"),
    ("reject", "reject"),
    ("allocate", "allocate"),
]
urlpatterns += [
    path(
        f"<int:project_id>/commission_funds/<int:commission_fund_id>/{url_suffix}",
        ProjectCommissionFundWorkflowViewSet.as_view({"post": action_name}),
        name=f"project_commission_fund_workflow_{action_name}",
    )
    for url_suffix, action_name in pcf_actions
]
