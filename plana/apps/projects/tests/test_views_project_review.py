"""List of tests done on project reviews views."""

from django.test import Client, TestCase
from django.urls import reverse
from rest_framework import status

from plana.apps.projects.models.project import Project


class ProjectReviewsViewsTests(TestCase):
    """Main tests class."""

    fixtures = [
        "tests/account_emailaddress.json",
        "associations_activityfield.json",
        "tests/associations_association.json",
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
        "mailtemplates",
        "mailtemplatevars",
        "projects_category.json",
        "tests/projects_project.json",
        "tests/projects_projectcategory.json",
        "tests/projects_projectcommissionfund.json",
        "tests/users_associationuser.json",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    @classmethod
    def setUpTestData(cls):
        """Start clients used on tests."""
        cls.client = Client()
        url_login = reverse("rest_login")

        cls.manager_general_user_id = 3
        cls.manager_general_user_name = "gestionnaire-svu@mail.tld"
        cls.general_client = Client()
        data_general = {
            "username": cls.manager_general_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.general_client.post(url_login, data_general)

        cls.manager_inst_user_id = 4
        cls.manager_inst_user_name = "gestionnaire-uha@mail.tld"
        cls.inst_client = Client()
        data_inst = {
            "username": cls.manager_inst_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.inst_client.post(url_login, data_inst)

        cls.student_misc_user_id = 9
        cls.student_misc_user_name = "etudiant-porteur@mail.tld"
        cls.student_misc_client = Client()
        data_student_misc = {
            "username": cls.student_misc_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.student_misc_client.post(url_login, data_student_misc)

        cls.student_offsite_user_id = 10
        cls.student_offsite_user_name = "etudiant-asso-hors-site@mail.tld"
        cls.student_offsite_client = Client()
        data_student_offsite = {
            "username": cls.student_offsite_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.student_offsite_client.post(url_login, data_student_offsite)

        cls.student_site_user_id = 11
        cls.student_site_user_name = "etudiant-asso-site@mail.tld"
        cls.student_site_client = Client()
        data_student_site = {
            "username": cls.student_site_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.student_site_client.post(url_login, data_student_site)

        cls.student_president_user_id = 13
        cls.student_president_user_name = "president-asso-site@mail.tld"
        cls.student_president_client = Client()
        data_student_president = {
            "username": cls.student_president_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.student_president_client.post(url_login, data_student_president)

    def test_get_project_review_by_id_404(self):
        """
        GET /projects/{id}/review .

        - The route returns a 404 if a wrong project id is given.
        """
        response = self.general_client.get(reverse("project_review_retrieve_update", kwargs={"pk": 99999}))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_project_review_by_id_forbidden_student(self):
        """
        GET /projects/{id}/review .

        - An student user not owning the project cannot execute this request.
        """
        response = self.student_offsite_client.get(reverse("project_review_retrieve_update", kwargs={"pk": 6}))
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_get_project_review_by_id(self):
        """
        GET /projects/{id}/review .

        - The route can be accessed by a manager user.
        - The route can be accessed by a student user.
        - Correct projects details are returned (test the "name" attribute).
        """
        project_id = 5
        project_test = Project.visible_objects.get(id=project_id)
        response = self.general_client.get(reverse("project_review_retrieve_update", kwargs={"pk": project_id}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], project_test.name)

        project_id = 6
        project_test = Project.visible_objects.get(id=project_id)
        response = self.student_president_client.get(reverse("project_review_retrieve_update", kwargs={"pk": project_id}))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], project_test.name)

    def test_patch_project_review_not_found(self):
        """
        PATCH /projects/{id}/review .

        - The route can be accessed by a student user.
        - Project must exist.
        """
        patch_data = {"review": "This is a review"}
        response = self.student_misc_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 999}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_patch_project_review_forbidden_student(self):
        """
        PATCH /projects/{id}/review .

        - An student user not owning the project cannot execute this request.
        """
        patch_data = {"review": "This is a review"}
        response = self.student_offsite_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 6}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_project_review_forbidden_user(self):
        """
        PATCH /projects/{id}/review .

        - The route can be accessed by a student user.
        - The project owner must be the authenticated user.
        """
        patch_data = {"review": "This was a great project"}
        response = self.student_site_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 5}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_project_review_manager_error(self):
        """
        PATCH /projects/{id}/review .

        - The route cannot be accessed by a manager user from the wrong perimeter.
        """
        patch_data = {"review": "This was a bad project"}
        response = self.inst_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 6}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_project_review_user_wrong_status(self):
        """
        PATCH /projects/{id}/review .

        - The route can be accessed by a student user.
        - Status must be draft.
        """
        patch_data = {"review": "This was a very bad project"}
        response = self.student_misc_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 7}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unauthorized_bearer_status", response.data)

        response = self.general_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 6}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unauthorized_validator_status", response.data)

    def test_patch_project_review_wrong_dates(self):
        """
        PATCH /projects/{id}review .

        - The route can be accessed by a student user.
        - Real start date cannot be set after real end date.
        """
        patch_data = {
            "real_start_date": "2099-12-25T14:00:00.000Z",
            "real_end_date": "2099-11-30T18:00:00.000Z",
        }
        response = self.student_president_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 6}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("dates_inconsistency", response.data)

    def test_patch_project_review_archived_status(self):
        """
        PATCH /projects/{id}review .

        - The route can be accessed by a student user.
        - Real start date cannot be set after real end date.
        """
        patch_data = {"review": "This was a very bad project"}
        response = self.student_president_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 9}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("project_archived", response.data)

    def test_patch_project_review_user_success(self):
        """
        PATCH /projects/{id}/review .

        - The route can be accessed by a student user.
        - The project is correctly updated in db.
        """
        patch_data = {"review": "This was a very bad project"}
        response = self.student_misc_client.patch(
            reverse("project_review_retrieve_update", kwargs={"pk": 5}), patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=5)
        self.assertEqual(project.review, patch_data["review"])
