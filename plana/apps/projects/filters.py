"""Custom filters for projects app."""

from django.db.models import Q
from django_filters import rest_framework as filters

from plana.filters import ChoiceInFilter, NumberInFilter
from .models import Project, ProjectCommissionFund


class ProjectFilter(filters.FilterSet):

    name = filters.CharFilter(method="filter_name")
    year = filters.NumberFilter(field_name="creation_date", lookup_expr="year")
    manual_identifier = filters.CharFilter(method="filter_manual_identifier")
    commission_id = filters.NumberFilter(field_name="projectcommissionfund__commission_fund__commission_id")
    commission_date = filters.DateFromToRangeFilter(field_name="projectcommissionfund__commission_fund__commission__commission_date")
    project_statuses = ChoiceInFilter(
        field_name='project_status',
        choices=Project.ProjectStatus.choices,
        help_text="Filter by Project Statuses codes."
    )
    with_comments = filters.BooleanFilter(
        field_name="projects",
        lookup_expr="isnull",
        help_text="Filter to get projects where comments are posted.",
        exclude=True
    )
    active_projects = filters.BooleanFilter(
        method="filter_active_projects",
        help_text="Filter to get projects where reviews are still pending.",
    )
    funds = NumberInFilter(field_name="projectcommissionfund__commission_fund__fund_id")
    association = filters.CharFilter(
        method="filter_association",
        help_text="Filter projects by association name or acronym (contains)."
    )
    user = filters.CharFilter(
        method="filter_user",
        help_text="Filter projects by user first_name, last_name or username (contains)."
    )
    edition_date = filters.DateFromToRangeFilter()
    category = filters.NumberFilter(field_name="categories")
    with_only_overdue_reviews = filters.BooleanFilter(method="filter_with_only_overdue_reviews")
    with_other_members_projects = filters.BooleanFilter(method="filter_with_other_members_projects")

    def filter_name(self, queryset, name, value):
        return queryset.filter(name__nospaces__unaccent__icontains=value.replace(" ", ""))

    def filter_manual_identifier(self, queryset, name, value):
        return queryset.filter(manual_identifier__nospaces__unaccent__icontains=value.replace(" ", ""))

    def filter_active_projects(self, queryset, name, value):
        inactive_statuses = Project.ProjectStatus.get_archived_project_statuses()
        if value:
            return queryset.exclude(project_status__in=inactive_statuses)
        else:
            return queryset.filter(project_status__in=inactive_statuses)

    def filter_association(self, queryset, name, value):
        return queryset.filter(
            Q(association__acronym__nospaces__unaccent__icontains=value.replace(" ", ""))
            | Q(association__name__nospaces__unaccent__icontains=value.replace(" ", ""))
        )

    def filter_user(self, queryset, name, value):
        return queryset.filter(
            Q(user__first_name__nospaces__unaccent__icontains=value.replace(" ", ""))
            | Q(user__last_name__nospaces__unaccent__icontains=value.replace(" ", ""))
            | Q(user__username__nospaces__unaccent__icontains=value.replace(" ", ""))
        )

    def filter_with_only_overdue_reviews(self, queryset, name, value):
        """
        Boolean filter with two specific filtering for display purposes
        True : Only returns projects with an overdue review, associated with specific review draft statuses
        False : Does nothing, can contain all authorized projects
        """
        if value:
            return queryset.filter(
                review_overdue_days__gte=1,
                project_status__in=Project.ProjectStatus.get_review_needed_project_statuses()
            )
        return queryset

    # TODO : unittests
    def filter_with_other_members_projects(self, queryset, name, value):
        """
        Boolean filter with two specific filtering for display purposes
        True : Does nothing, returns the queryset as is
        False : Only returns projects that the request user can actually manage
            (exclude projects from other association members except if user can be president in association)
        """
        if value is False:
            user = self.request.user
            other_members_projects = [project.pk for project in queryset if not user.can_edit_project(project)]
            return queryset.exclude(pk__in=other_members_projects)
        return queryset

    class Meta:
        model = Project
        fields = [
            "user_id",
            "association_id"
        ]


class ProjectCommissionFundFilter(filters.FilterSet):

    commission_id = filters.NumberFilter(field_name="commission_fund__commission_id")

    class Meta:
        model = ProjectCommissionFund
        fields = [
            'project_id'
        ]
