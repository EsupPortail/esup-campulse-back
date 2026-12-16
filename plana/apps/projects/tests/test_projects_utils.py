"""Unittests for projects utils."""

from unittest.mock import Mock

from django.test import TestCase

from plana.apps.projects.models import Project
from plana.apps.projects.utils import get_missing_documents_names
from plana.apps.users.models.user import User


class ProjectUtilsTestCase(TestCase):
    """Tests class for project utils."""

    fixtures = [
        "tests/associations_association.json",
        "associations_activityfield.json",
        "auth_group.json",
        "auth_permission.json",
        "tests/commissions_fund.json",
        "tests/commissions_commission.json",
        "tests/commissions_commissionfund.json",
        "tests/contents_setting.json",
        "tests/documents_document.json",
        "tests/documents_documentupload.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "projects_category.json",
        "tests/projects_project.json",
        "tests/projects_projectcategory.json",
        "tests/projects_projectcomment.json",
        "tests/projects_projectcommissionfund.json",
        "tests/users_associationuser.json",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    def setUp(self):
        self.user = User.objects.get(pk=3)
        self.request = Mock(user=self.user)

        self.manager_user = User.objects.get(pk=13)
        self.manager_request = Mock(user=self.manager_user)

        self.project = Project.objects.get(pk=2)
        self.project_without_document = Project.objects.get(pk=3)

    def test_get_missing_documents_names_empty(self):
        missing = get_missing_documents_names(
            self.project,
            Project.ProjectStatus.PROJECT_PROCESSING,
        )
        self.assertEqual(missing, "")

    def test_get_missing_documents_names_missing_documents(self):
        missing = get_missing_documents_names(
            self.project_without_document,
            Project.ProjectStatus.PROJECT_PROCESSING,
        )
        self.assertIn("CHARTE_CULTURE_ACTIONS", missing)
        self.assertIn("RGPD_CULTURE_ACTIONS", missing)
        self.assertIn("BUDGET_PREVISIONNEL", missing)
        self.assertIn("JUSTIFICATIF_PROJET_1", missing)
        self.assertIn("JUSTIFICATIF_PROJET_2", missing)
