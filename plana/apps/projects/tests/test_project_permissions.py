"""Unittests for projects custom permissions."""
from unittest.mock import Mock
from django.test import TestCase

from plana.apps.projects.permissions import CanAccessOrEditProjectPermission, ManageWorkflowProjectPermission, \
    SubmitProjectPermission


class CanAccessOrEditProjectPermissionTestCase(TestCase):

    def setUp(self):
        self.permission = CanAccessOrEditProjectPermission()
        self.workflow_permission = ManageWorkflowProjectPermission()
        self.submit_project_permission = SubmitProjectPermission()
        self.request = Mock()
        self.request.user = Mock()
        self.view = Mock()

    def test_can_access_or_edit_project_permission_has_permission(self):
        self.request.user.is_authenticated = True
        self.assertTrue(self.permission.has_permission(self.request, self.view))

        self.request.user.is_authenticated = False
        self.assertFalse(self.permission.has_permission(self.request, self.view))

        self.request.user = None
        self.assertFalse(self.permission.has_permission(self.request, self.view))

    def test_can_access_or_edit_project_permission_has_object_permission_safe_methods(self):
        safe_methods = ('GET', 'HEAD', 'OPTIONS')
        project = Mock(spec=[])

        for method in safe_methods:
            self.request.user.reset_mock()

            self.request.user.can_access_project.return_value = True
            self.request.method = method
            has_perm = self.permission.has_object_permission(self.request, self.view, project)

            self.assertTrue(has_perm)
            self.request.user.can_access_project.assert_called_once_with(project)
            self.request.user.can_edit_project.assert_not_called()

    def test_can_access_or_edit_project_permission_has_object_permission_unsafe_methods(self):
        unsafe_methods = ('POST', 'PUT', 'PATCH', 'DELETE')
        project = Mock(spec=[])

        for method in unsafe_methods:
            self.request.user.reset_mock()

            self.request.user.can_edit_project.return_value = True
            self.request.method = method
            has_perm = self.permission.has_object_permission(self.request, self.view, project)

            self.assertTrue(has_perm)
            self.request.user.can_edit_project.assert_called_with(project)
            self.request.user.can_access_project.assert_not_called()

    def test_can_access_or_edit_project_permission_has_object_permission_linked_object(self):
        # Simulating an object linked to a project here
        parent_project = Mock()
        linked_obj = Mock(project=parent_project)

        self.request.method = 'GET'
        self.request.user.can_access_project.return_value = True
        has_perm = self.permission.has_object_permission(self.request, self.view, linked_obj)
        self.assertTrue(has_perm)
        self.request.user.can_access_project.assert_called_once_with(parent_project)

    def test_manage_workflow_permission_has_permission(self):
        self.request.user = Mock(is_authenticated=True, is_staff=True)
        self.assertTrue(self.workflow_permission.has_permission(self.request, self.view))

        self.request.user = Mock(is_authenticated=True, is_staff=False)
        self.assertFalse(self.workflow_permission.has_permission(self.request, self.view))

        self.request.user = Mock(is_authenticated=False, is_staff=False)
        self.assertFalse(self.workflow_permission.has_permission(self.request, self.view))

        self.request.user = None
        self.assertFalse(self.workflow_permission.has_permission(self.request, self.view))

    def test_manage_workflow_permission_has_object_permission(self):
        project = Mock(spec=[])

        # With perm
        self.request.user = Mock()
        self.request.user.can_edit_project.return_value = True
        self.request.user.has_perm.return_value = True
        self.assertTrue(self.workflow_permission.has_object_permission(self.request, self.view, project))
        self.request.user.can_edit_project.assert_called_once_with(project)
        self.request.user.has_perm.assert_called_once_with("projects.change_project_as_validator")

        # Without perm
        self.request.user = Mock()
        self.request.user.can_edit_project.return_value = True
        self.request.user.has_perm.return_value = False
        self.assertFalse(self.workflow_permission.has_object_permission(self.request, self.view, project))
        self.request.user.can_edit_project.assert_called_once_with(project)
        self.request.user.has_perm.assert_called_once_with("projects.change_project_as_validator")

        # Without project access
        self.request.user = Mock()
        self.request.user.can_edit_project.return_value = False
        self.request.user.has_perm.return_value = True
        self.assertFalse(self.workflow_permission.has_object_permission(self.request, self.view, project))
        self.request.user.can_edit_project.assert_called_once_with(project)
        self.request.user.has_perm.assert_not_called()

    def test_submit_project_permission_has_permission(self):
        self.request.user = Mock(is_authenticated=True, is_staff=False)
        self.request.user.has_perm.return_value = True
        self.assertTrue(self.submit_project_permission.has_permission(self.request, self.view))

        # Manager case
        self.request.user = Mock(is_authenticated=True, is_staff=True)
        self.request.user.has_perm.return_value = True
        self.assertFalse(self.submit_project_permission.has_permission(self.request, self.view))

        self.request.user = Mock(is_authenticated=False, is_staff=False)
        self.assertFalse(self.submit_project_permission.has_permission(self.request, self.view))

        self.request.user = None
        self.assertFalse(self.submit_project_permission.has_permission(self.request, self.view))

        # Not manager but not permission
        self.request.user = Mock(is_authenticated=True, is_staff=False)
        self.request.user.has_perm.return_value = False
        self.assertFalse(self.submit_project_permission.has_permission(self.request, self.view))

    def test_submit_project_permission_has_object_permission(self):
        project = Mock(spec=[])

        # With perm
        self.request.user = Mock()
        self.request.user.can_edit_project.return_value = True
        self.request.user.has_perm.return_value = True
        self.assertTrue(self.submit_project_permission.has_object_permission(self.request, self.view, project))
        self.request.user.can_edit_project.assert_called_once_with(project)
        self.request.user.has_perm.assert_called_once_with("projects.change_project_as_bearer")

        # Without perm
        self.request.user = Mock()
        self.request.user.can_edit_project.return_value = True
        self.request.user.has_perm.return_value = False
        self.assertFalse(self.submit_project_permission.has_object_permission(self.request, self.view, project))
        self.request.user.can_edit_project.assert_called_once_with(project)
        self.request.user.has_perm.assert_called_once_with("projects.change_project_as_bearer")

        # Without project access
        self.request.user = Mock()
        self.request.user.can_edit_project.return_value = False
        self.request.user.has_perm.return_value = True
        self.assertFalse(self.submit_project_permission.has_object_permission(self.request, self.view, project))
        self.request.user.can_edit_project.assert_called_once_with(project)
        self.request.user.has_perm.assert_not_called()

