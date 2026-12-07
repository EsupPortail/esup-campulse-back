"""Unittests for projects utils."""

from unittest.mock import patch, Mock

from django.db import IntegrityError
from django.test import TestCase

from plana.apps.projects.models import ProjectComment, Project
from plana.apps.projects.utils import apply_project_workflow_transition, get_missing_documents_names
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

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_apply_project_workflow_transition_needs_id(self, mock_send_notification):
        ProjectComment.objects.filter(project=self.project).delete()
        self.project.manual_identifier = None
        self.project.save()
        with self.captureOnCommitCallbacks(execute=True):
            apply_project_workflow_transition(
                request=self.request,
                project_obj=self.project,
                new_status=Project.ProjectStatus.PROJECT_PROCESSING,
                comment=None,
                needs_id=True,
            )

        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_PROCESSING)
        self.assertNotEqual(self.project.manual_identifier, None)
        self.assertEqual(ProjectComment.objects.filter(project=self.project).count(), 0)
        mock_send_notification.assert_called_once_with(request=self.request, project_obj=self.project)

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_apply_project_workflow_transition_comment(self, mock_send_notification):
        with patch.object(self.project, "apply_manual_identifier") as mock_apply_id:
            with self.captureOnCommitCallbacks(execute=True):
                apply_project_workflow_transition(
                    request=self.manager_request,
                    project_obj=self.project,
                    new_status=Project.ProjectStatus.PROJECT_REJECTED,
                    comment="Project rejected."
                )

        mock_apply_id.assert_not_called()
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_REJECTED)
        self.assertTrue(
            ProjectComment.objects.filter(
                project=self.project,
                text="Project rejected.",
                is_visible=True,
                user=self.manager_user
            ).exists()
        )
        mock_send_notification.assert_called_once_with(request=self.manager_request, project_obj=self.project)

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_apply_project_workflow_transition_basic(self, mock_send_notification):
        ProjectComment.objects.filter(project=self.project).delete()
        with patch.object(self.project, "apply_manual_identifier") as mock_apply_id:
            with self.captureOnCommitCallbacks(execute=True):
                apply_project_workflow_transition(
                    request=self.manager_request,
                    project_obj=self.project,
                    new_status=Project.ProjectStatus.PROJECT_VALIDATED,
                    comment=None,
                )

        mock_apply_id.assert_not_called()
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_VALIDATED)
        self.assertEqual(ProjectComment.objects.filter(project=self.project).count(), 0)
        mock_send_notification.assert_called_once_with(request=self.manager_request, project_obj=self.project)

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_apply_project_workflow_transition_failed_transaction(self, mock_send_notification):
        """Nothing should happen in case of an error occurring during the transaction"""
        ProjectComment.objects.filter(project=self.project).delete()
        initial_status = self.project.project_status

        with patch.object(ProjectComment.objects, "create", side_effect=IntegrityError("DB error")):
            with self.captureOnCommitCallbacks(execute=True):
                with self.assertRaises(IntegrityError):
                    apply_project_workflow_transition(
                        request=self.manager_request,
                        project_obj=self.project,
                        new_status=Project.ProjectStatus.PROJECT_REJECTED,
                        comment="Project Rejected.",
                    )

        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, initial_status)
        self.assertEqual(ProjectComment.objects.filter(project=self.project).count(), 0)
        mock_send_notification.assert_not_called()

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
