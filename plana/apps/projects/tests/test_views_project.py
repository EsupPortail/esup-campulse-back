"""List of tests done on projects views."""

import json
from unittest.mock import patch

from django.core import mail
from django.db import models
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from plana.apps.associations.models.association import Association
from plana.apps.commissions.models.commission import Commission
from plana.apps.commissions.models.commission_fund import CommissionFund
from plana.apps.documents.models.document import Document
from plana.apps.documents.models.document_upload import DocumentUpload
from plana.apps.history.models.history import History
from plana.apps.institutions.models.institution import Institution
from plana.apps.projects.models.project import Project
from plana.apps.projects.models.project_comment import ProjectComment
from plana.apps.projects.models.project_commission_fund import ProjectCommissionFund
from plana.apps.users.models.user import AssociationUser, GroupInstitutionFundUser


class ProjectsViewsTests(TestCase):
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

        cls.manager_institution_user_id = 4
        cls.manager_institution_user_name = "gestionnaire-uha@mail.tld"
        cls.institution_client = Client()
        data_institution = {
            "username": cls.manager_institution_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.institution_client.post(url_login, data_institution)

        cls.fund_user_id = 6
        cls.fund_user_name = "membre-fsdie-idex@mail.tld"
        cls.fund_client = Client()
        data_fund = {
            "username": cls.fund_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.fund_client.post(url_login, data_fund)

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

    def test_get_project_student(self):
        """
        GET /projects/ .

        - A student user gets projects where rights are OK.
        """
        ProjectCommissionFund.objects.get(project_id=1).delete()
        response = self.student_misc_client.get("/projects/")
        user_associations_ids = AssociationUser.objects.filter(user_id=self.student_misc_user_id).values_list(
            "association_id"
        )
        user_projects_cnt = Project.visible_objects.filter(
            models.Q(user_id=self.student_misc_user_id) | models.Q(association_id__in=user_associations_ids)
        ).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(content["results"]), user_projects_cnt)

    def test_get_project_fund_member(self):
        """
        GET /projects/ .

        - A fund member gets only validated projects.
        """
        response = self.fund_client.get("/projects/")
        fund_projects_cnt = Project.visible_objects.filter(
            id__in=ProjectCommissionFund.objects.filter(
                commission_fund_id__in=CommissionFund.objects.filter(
                    fund_id__in=GroupInstitutionFundUser.objects.filter(user_id=self.fund_user_id).values_list(
                        "fund_id"
                    )
                ).values_list("id")
            ).values_list("project_id"),
            project_status__in=Project.ProjectStatus.get_commissionnable_project_statuses(),
        ).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(content["results"]), fund_projects_cnt)

    def test_get_project_institution(self):
        """
        GET /projects/ .

        - An institution manager gets projects where rights are OK.
        """
        response = self.institution_client.get("/projects/")
        user_institutions_ids = Institution.objects.filter(
            id__in=GroupInstitutionFundUser.objects.filter(user_id=self.manager_institution_user_id).values_list(
                "institution_id"
            )
        )
        association_projects_cnt = Project.visible_objects.filter(
            association_id__in=Association.objects.filter(institution_id__in=user_institutions_ids).values_list("id")
        ).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(content["results"]), association_projects_cnt)

    def test_get_project_manager(self):
        """
        GET /projects/ .

        - A general manager user gets all projects except DRAFT ones.
        - Search filters are available.
        """
        response = self.general_client.get("/projects/")
        projects_cnt = Project.visible_objects.all().exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(content["results"]), projects_cnt)

        similar_names = [
            "Projet en cours porté par une association",
            "projet en cours porté par une association",
            "Projetencoursporteparuneassociation",
            "projetencoursporteparuneassociation",
            " Projet en cours porté par une association ",
            "Prôjêt èn coûrs porté pàr üne ässocîation",
            "cours porte par une association",
        ]
        for similar_name in similar_names:
            response = self.general_client.get(f"/projects/?name={similar_name}")
            self.assertEqual(response.data["results"][0]["name"], similar_names[0])

        similar_identifiers = [
            "20890001",
            "2089 0001",
            "2089",
        ]
        for similar_identifier in similar_identifiers:
            response = self.general_client.get(f"/projects/?manual_identifier={similar_identifier}")
            returned_identifiers = [
                item["manual_identifier"] for item in response.data["results"]
            ]
            self.assertIn(similar_identifiers[0], returned_identifiers)

        year = 2099
        response = self.general_client.get(f"/projects/?year={year}")
        projects_cnt = Project.visible_objects.filter(creation_date__year=year).exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), projects_cnt)

        response = self.general_client.get(f"/projects/?user_id={self.student_misc_user_id}")
        projects_cnt = Project.visible_objects.filter(user_id=self.student_misc_user_id).exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), projects_cnt)

        association_id = 2
        response = self.general_client.get(f"/projects/?association_id={association_id}")
        projects_cnt = Project.visible_objects.filter(association_id=association_id).exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), projects_cnt)

        project_statuses = ["PROJECT_DRAFT", "PROJECT_VALIDATED"]
        response = self.general_client.get(f"/projects/?project_statuses={','.join(str(x) for x in project_statuses)}")
        projects_cnt = Project.visible_objects.filter(project_status__in=project_statuses).exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), projects_cnt)

        commission = 2
        response = self.general_client.get(f"/projects/?commission_id={commission}")
        projects_cnt = Project.visible_objects.filter(
            id__in=ProjectCommissionFund.objects.filter(
                commission_fund_id__in=CommissionFund.objects.filter(commission_id=commission).values_list("id")
            ).values_list("project_id")
        ).exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT).count()
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), projects_cnt)

        projects_ids_with_comments = ProjectComment.objects.all().exclude(project__project_status=Project.ProjectStatus.PROJECT_DRAFT).values_list("project_id")
        response = self.general_client.get("/projects/?with_comments=true")
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), len(projects_ids_with_comments))
        response = self.general_client.get("/projects/?with_comments=false")
        content = json.loads(response.content.decode("utf-8"))
        self.assertNotEqual(len(content["results"]), len(projects_ids_with_comments))

        inactive_statuses = Project.ProjectStatus.get_archived_project_statuses()
        inactive_projects = Project.visible_objects.filter(project_status__in=inactive_statuses).exclude(project_status=Project.ProjectStatus.PROJECT_DRAFT)
        response = self.general_client.get("/projects/?active_projects=false")
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), inactive_projects.count())
        inactive_statuses.append(Project.ProjectStatus.PROJECT_DRAFT)
        active_projects = Project.visible_objects.exclude(project_status__in=inactive_statuses)
        response = self.general_client.get("/projects/?active_projects=true")
        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(content["results"]), active_projects.count())

    def test_get_project_manager_filter_only_overdue_reviews(self):
        """
        GET /projects/ .

        - A general manager can filter projects cto retrieve only those with overdue reviews
        """
        Project.objects.filter(pk__in=[5, 7]).update(planned_end_date=timezone.datetime(year=2026, month=6, day=1))
        project_with_review_overdue_days = Project.objects.filter(pk=5).annotate_projects_data().first()
        response = self.general_client.get(reverse("project_list_create"), data={"with_only_overdue_reviews": True})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], project_with_review_overdue_days.name)

    def test_post_project_bad_request(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - Project must have at least one affectation (user or association).
        - If linked to an association, the association must already exist.
        - Project cannot have multiple affectations.
        """
        project_data = {
            "name": "Testing creation",
            "goals": "Goals",
            "planned_location": "address",
        }
        response = self.student_site_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("missing_affectation", response.data)

        project_data["association"] = 9999
        response = self.student_site_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("association", response.data)

        project_data["association"] = 2
        project_data["user"] = self.student_president_user_id
        GroupInstitutionFundUser.objects.create(user_id=self.student_president_user_id, group_id=6)
        response = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("affectation_inconsistency", response.data)

    def test_post_project_forbidden_user(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - User must have 'can_submit_projects' attribute set to True to sumbit a project.
        - User in the request must be the authenticated user.
        """
        project_data = {
            "name": "Testing creation",
            "goals": "Goals",
            "planned_location": "address",
            "user": 10,
        }
        response = self.student_offsite_client.post(reverse("project_list_create"), data=project_data)
#        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("user_cannot_submit_projects", response.data)

        project_data["user"] = 999
        response = self.student_site_client.post(reverse("project_list_create"), data=project_data)
#        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("user", response.data)

    def test_post_project_forbidden_association(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - Association must have 'can_submit_project' attribute set to True to submit projects.
        - Association must have 'is_enabled' attribute set to True to submit projects.
        """
        project_data = {
            "name": "Testing creation",
            "goals": "Goals",
            "planned_location": "address",
            "association": 2,
        }
        Association.objects.filter(pk=project_data["association"]).update(can_submit_projects=False, is_enabled=True)
        response_submit = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response_submit.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("asso_cannot_submit_projects", response_submit.data)

        Association.objects.filter(pk=project_data["association"]).update(can_submit_projects=True, is_enabled=False)
        response_enabled = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response_enabled.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("asso_cannot_submit_projects", response_enabled.data)

    def test_post_project_forbidden_association_role(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - The authenticated user must be a member of the association to create projects related to it.
        - User must be president or delegated president of its association to submit projects.
        """
        project_data = {
            "name": "Testing creation",
            "goals": "Goals",
            "planned_location": "address",
            "association": 1,
        }
        response = self.student_site_client.post(reverse("project_list_create"), data=project_data)
#        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("not_president", response.data)

        project_data["association"] = 2
        response = self.student_site_client.post(reverse("project_list_create"), data=project_data)
#       self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("not_president", response.data)

    def test_post_project_association_wrong_audience(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - Number of students in audience cannot exceed number of all people in audience.
        """
        project_data = {
            "name": "Testing creation",
            "association": 2,
            "association_user": 5,
            "amount_students_audience": 1000,
            "amount_all_audience": 8,
        }
        response = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("audience_inconsistency", response.data)

    def test_post_project_association_wrong_dates(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - Planned start date cannot be set after planned end date.
        """
        project_data = {
            "name": "Testing creation",
            "association": 2,
            "association_user": 5,
            "planned_start_date": "2099-12-25T14:00:00.000Z",
            "planned_end_date": "2099-11-30T18:00:00.000Z",
        }
        response = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("dates_inconsistency", response.data)

    def test_post_project_wrong_association_user(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - A linked user from an association cannot be added to a user project.
        """
        project_data = {
            "name": "Testing creation association",
            "goals": "Goals",
            "planned_location": "address",
            "user": 9,
            "association_user": 2,
        }
        response = self.student_misc_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("affectation_inconsistency", response.data)

    def test_post_project_association_wrong_user(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - The linked user from the association must be set with an association.
        - The linked user from the association must be correct.
        """
        project_data = {
            "name": "Testing creation association",
            "goals": "Goals",
            "planned_location": "address",
            "association_user": 2,
        }
        response = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("missing_association", response.data)

        project_data["association"] = 2
        response = self.student_president_client.post(reverse("project_list_create"), data=project_data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("association_user_inconsistency", response.data)

    def test_post_project_association_success(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - To create a project for an association, the authenticated user must be president.
        - Project is created in database.
        """
        project_data = {
            "name": "Testing creation association",
            "goals": "Goals",
            "planned_location": "address",
            "association": 2,
            "association_user": 5,
        }
        response = self.student_president_client.post("/projects/", project_data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        results = Project.visible_objects.filter(name="Testing creation association")
        self.assertEqual(len(results), 1)

    def test_post_project_user_success(self):
        """
        POST /projects/ .

        - The route can be accessed by a student user.
        - The user in the request must be the authenticated user.
        - Project is created in database.
        """
        project_data = {
            "name": "Testing creation user",
            "goals": "Goals",
            "planned_location": "address",
            "user": self.student_misc_user_id,
        }
        response = self.student_misc_client.post("/projects/", project_data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        results = Project.visible_objects.filter(name="Testing creation user")
        self.assertEqual(len(results), 1)

    def test_get_project_by_id_404(self):
        """
        GET /projects/{id} .

        - The route returns a 404 if a wrong project id is given.
        """
        response = self.general_client.get("/projects/99999")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_project_by_id_forbidden_student(self):
        """
        GET /projects/{id} .

        - An student user not owning the project cannot execute this request.
        """
        response = self.student_offsite_client.get("/projects/1")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_get_project_by_id_forbidden_fund_member(self):
        """
        GET /projects/{id} .

        - An fund member cannot see a project not linked to the fund.
        - An fund member cannot see an unvalidated project.
        """
        response = self.fund_client.get("/projects/1")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        response = self.fund_client.get("/projects/2")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_get_project_by_id(self):
        """
        GET /projects/{id} .

        - The route can be accessed by a manager user.
        - The route can be accessed by a student user.
        - Correct projects details are returned (test the "name" attribute).
        """
        project_id = 1
        project_test = Project.visible_objects.get(id=project_id)
        response = self.general_client.get(f"/projects/{project_id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(content["name"], project_test.name)

        project_id = 2
        project_test = Project.visible_objects.get(id=project_id)
        response = self.student_president_client.get(f"/projects/{project_id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        content = json.loads(response.content.decode("utf-8"))
        self.assertEqual(content["name"], project_test.name)

    def test_patch_project_not_found(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - Project must exist.
        """
        patch_data = {"goals": "Testing patching"}
        response = self.student_misc_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 999}),
            data=patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_patch_project_forbidden_student(self):
        """
        PATCH /projects/{id} .

        - An student user not owning the project cannot execute this request.
        """
        patch_data = {"name": "Test anonymous"}
        response = self.student_offsite_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 1}),
            data=patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_project_forbidden_user(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - The project owner must be the authenticated user.
        """
        patch_data = {"description": "new desc"}
        response = self.student_site_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 1}),
            data=patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_project_user_wrong_status(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - Status must be draft.
        """
        project_id = 3
        patch_data = {"summary": "new summary"}
        response = self.student_misc_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": project_id}),
            data=patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("unauthorized_bearer_status", response.data)

    def test_patch_project_expired_commission(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - The project must be linked to non expired commission dates.
        """
        expired_commission_date = Commission.objects.get(id=1)
        expired_commission_date.submission_date = "1968-05-03"
        expired_commission_date.save()
        patch_data = {"summary": "new summary"}
        response = self.student_misc_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 1}),
            data=patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("expired_commission", response.data)

    def test_patch_project_association_wrong_audience(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - Number of students in audience cannot exceed number of all people in audience.
        """
        project_data = {
            "amount_students_audience": 1000,
            "amount_all_audience": 8,
        }
        response = self.student_president_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 2}),
            data=project_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("audience_inconsistency", response.data)

    def test_patch_project_association_wrong_dates(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - Planned start date cannot be set after planned end date.
        """
        project_data = {
            "planned_start_date": "2099-12-25T14:00:00.000Z",
            "planned_end_date": "2099-11-30T18:00:00.000Z",
        }
        response = self.student_president_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 2}),
            data=project_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("dates_inconsistency", response.data)

    def test_patch_project_wrong_association_user(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - A linked user from an association cannot be added to a user project.
        """
        project_data = {"association_user": 2}
        response = self.student_misc_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 1}),
            data=project_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("affectation_inconsistency", response.data)

    def test_patch_project_association_wrong_user(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - The linked user from the association must be correct.
        """
        project_data = {"association_user": 2}
        response = self.student_president_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": 2}),
            data=project_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("wrong_association", response.data)

    def test_patch_project_commission_dates_past(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - The commission edition_date must be in the future
        """
        project_id = 1
        Project.objects.filter(pk=project_id).update(project_status=Project.ProjectStatus.PROJECT_DRAFT_PROCESSED)
        Commission.objects.filter(pk=1).update(edition_date="2000-01-01")
        patch_data = {"summary": "test"}
        response = self.student_misc_client.patch(
            reverse("project_retrieve_update_destroy", kwargs={"pk": project_id}),
            data=patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("past_edition_date", response.data)

    def test_patch_project_manager_success(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a manager user, but for some fields only.
        """
        project_id = 3
        patch_data = {
            "description": "new desc",
            "planned_end_date": "2099-12-25T14:00:00.000000Z",
        }
        response = self.general_client.patch(f"/projects/{project_id}", patch_data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        project = Project.visible_objects.get(id=project_id)
        self.assertNotEqual(project.description, patch_data["description"])
        self.assertEqual(
            project.planned_end_date.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            patch_data["planned_end_date"],
        )

    def test_patch_project_user_success(self):
        """
        PATCH /projects/{id} .

        - The route can be accessed by a student user.
        - The project is correctly updated in db.
        """
        project_id = 1
        patch_data = {"summary": "new summary"}
        response = self.student_misc_client.patch(
            f"/projects/{project_id}", patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=project_id)
        self.assertEqual(project.summary, "new summary")

    def test_delete_project_not_found(self):
        """
        DELETE /projects/{id} .

        - The route can be accessed by a student user.
        - Project must exist.
        """
        response = self.student_misc_client.delete("/projects/999")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_project_forbidden_student(self):
        """
        DELETE /projects/{id} .

        - An student user not owning the project cannot execute this request.
        """
        response = self.student_offsite_client.delete("/projects/1")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_project_forbidden_user(self):
        """
        DELETE /projects/{id} .

        - The route can be accessed by a student user.
        - The project owner must be the authenticated user.
        """
        response = self.student_site_client.delete("/projects/1")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_project_user_success(self):
        """
        DELETE /projects/{id} .

        - The route can be accessed by a student user.
        - The project is correctly deleted in db.
        """
        project_id = 1
        response = self.student_misc_client.delete(f"/projects/{project_id}")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(0, len(Project.visible_objects.filter(id=project_id)))

        project_id = 3
        response = self.student_misc_client.delete(f"/projects/{project_id}")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(1, len(Project.visible_objects.filter(id=project_id)))

    def test_patch_project_status_forbidden(self):
        """
        PATCH /projects/{id}/status .

        - A student must have correct permissions to execute this request.
        """
        patch_data = {"project_status": "PROJECT_REJECTED"}
        response = self.student_misc_client.patch(
            "/projects/2/status", data=patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_patch_project_status_not_found(self):
        """
        PATCH /projects/{id}/status .

        - Project must exist.
        """
        patch_data = {"project_status": "PROJECT_REJECTED"}
        response = self.general_client.patch("/projects/999/status", patch_data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_patch_project_status_student(self):
        """
        PATCH /projects/{id}/status .

        - A student user cannot execute this request if status is not allowed.
        - A student user can execute this request if status is allowed.
        - A student user cannot execute this request if commission edition_date is in the past for some statuses.
        - A student user cannot execute this request if the project has not applied to a commission yet.
        """
        project_id = 1
        self.assertFalse(len(mail.outbox))
        patch_data = {"project_status": "PROJECT_REJECTED"}
        response = self.student_misc_client.patch(f"/projects/{project_id}/status", patch_data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("forbidden_status", response.data)
        self.assertFalse(len(mail.outbox))

        patch_data = {"project_status": "PROJECT_PROCESSING"}
        response = self.student_misc_client.patch(f"/projects/{project_id}/status", patch_data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=project_id)
        self.assertEqual(project.project_status, "PROJECT_PROCESSING")
        self.assertTrue(len(mail.outbox))

        response = self.student_president_client.patch(
            "/projects/2/status", patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=2)
        self.assertEqual(project.project_status, "PROJECT_PROCESSING")

        Project.objects.filter(pk=project_id).update(project_status=Project.ProjectStatus.PROJECT_DRAFT_PROCESSED)
        Commission.objects.filter(pk=1).update(edition_date="2000-01-01")
        response = self.student_misc_client.patch(f"/projects/{project_id}/status", patch_data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("past_edition_date", response.data)

        Project.objects.filter(pk=project_id).update(project_status=Project.ProjectStatus.PROJECT_DRAFT)
        ProjectCommissionFund.objects.filter(project_id=project_id).delete()
        response = self.student_misc_client.patch(f"/projects/{project_id}/status", patch_data, content_type="application/json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("no_commission", response.data)

    def test_patch_project_status_manager_bad_request(self):
        """
        PATCH /projects/{id}/status .

        - A manager user cannot execute this request if status is not allowed.
        - Statuses must follow order defined in ProjectStatus sub-model.
        - Archived statuses cannot be updated anymore.
        """
        # Status not allowed
        project_id = 3
        patch_data = {"project_status": "PROJECT_REVIEW_PROCESSING"}
        response = self.general_client.patch(
            f"/projects/{project_id}/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("forbidden_status", response.data)

        # Status inconsistency
        patch_data = {"project_status": "PROJECT_REVIEW_DRAFT"}
        response = self.general_client.patch(
            f"/projects/{project_id}/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status_inconsistency", response.data)

        # Archived project
        patch_data = {"project_status": "PROJECT_REVIEW_DRAFT"}
        response = self.general_client.patch(
            f"/projects/9/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("archived_project", response.data)

    def test_patch_project_status_manager_ok(self):
        """
        PATCH /projects/{id}/status .

        - A manager user can execute this request if status is allowed.
        - PROJECT_VALIDATED Event is stored in History.
        """
        project_id = 3
        patch_data = {"project_status": "PROJECT_REJECTED"}
        response = self.general_client.patch(
            f"/projects/{project_id}/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=project_id)
        self.assertEqual(project.project_status, "PROJECT_REJECTED")

        patch_data = {"project_status": "PROJECT_VALIDATED"}
        response = self.general_client.patch(
            "/projects/4/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(History.objects.filter(action_title="PROJECT_VALIDATED").count(), 1)
        project = Project.visible_objects.get(id=4)
        self.assertEqual(project.project_status, "PROJECT_VALIDATED")

    def test_patch_project_status_manager_rollback(self):
        """
        PATCH /projects/{id}/status .

        - Cannot roll back to a previous status, except if allowed in order.
        """
        project_id = 3
        project = Project.visible_objects.get(id=project_id)
        project.project_status = "PROJECT_REVIEW_DRAFT"
        project.save()
        patch_data = {"project_status": "PROJECT_VALIDATED"}
        response = self.general_client.patch(
            f"/projects/{project_id}/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status_inconsistency", response.data)

        project = Project.visible_objects.get(id=project_id)
        project.project_status = "PROJECT_REVIEW_PROCESSING"
        project.save()
        patch_data = {"project_status": "PROJECT_REVIEW_DRAFT"}
        response = self.general_client.patch(
            f"/projects/{project_id}/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_patch_project_association_status_missing_documents(self):
        """
        PATCH /projects/{id}/status .

        - The route can be accessed by a student president.
        - Project cannot be updated if documents are missing.
        """
        document = Document.objects.get(id=19)
        DocumentUpload.objects.get(document=document.id, project_id=2).delete()
        ProjectCommissionFund.objects.create(project_id=2, commission_fund_id=3)
        patch_data = {"project_status": "PROJECT_PROCESSING"}
        response = self.student_president_client.patch(
            "/projects/2/status", patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("missing_documents", response.data)
        project = Project.visible_objects.get(id=2)
        self.assertEqual(project.project_status, "PROJECT_DRAFT")

    def test_patch_project_processing_association_status(self):
        """
        PATCH /projects/{id}/status .

        - The route can be accessed by a student president.
        - The project is correctly updated in db.
        """
        self.assertFalse(len(mail.outbox))
        patch_data = {"project_status": "PROJECT_PROCESSING"}
        response = self.student_president_client.patch(
            "/projects/2/status", patch_data, content_type="application/json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=2)
        self.assertEqual(project.project_status, "PROJECT_PROCESSING")
        self.assertTrue(len(mail.outbox))

    def test_patch_project_review_processing_association_status(self):
        """
        PATCH /projects/{id}/status .

        - The route can be accessed by a student president.
        - The project is correctly updated in db.
        """
        project_id = 6
        project = Project.visible_objects.get(id=project_id)
        project.project_status = "PROJECT_REVIEW_DRAFT"
        project.save()

        self.assertFalse(len(mail.outbox))
        ProjectCommissionFund.objects.create(project_id=project_id, commission_fund_id=3)
        patch_data = {"project_status": "PROJECT_REVIEW_PROCESSING"}
        response = self.student_president_client.patch(
            f"/projects/{project_id}/status",
            patch_data,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project = Project.visible_objects.get(id=project_id)
        self.assertEqual(project.project_status, "PROJECT_REVIEW_PROCESSING")
        self.assertTrue(len(mail.outbox))

    def test_postpone_project_view_bad_request(self):
        response = self.general_client.patch(
            reverse("project_commission_postpone_view", kwargs={"project_id": 1}),
            data={"new_commission_id": 2},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("commission_not_eligible", response.data)

    def test_postpone_project_view_ok(self):
        project_id = 1
        self.assertFalse(len(mail.outbox))
        response = self.general_client.patch(
            reverse("project_commission_postpone_view", kwargs={"project_id": project_id}),
            data={"new_commission_id": 3},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Ensure all pcf have been updated and an email has been sent
        commission_funds_ids = list(
            ProjectCommissionFund.objects.filter(project_id=project_id).values_list("commission_fund_id", flat=True)
        )
        self.assertCountEqual(commission_funds_ids, [5])
        self.assertTrue(len(mail.outbox))


class ProjectStatusWorkflowViewSetTestCase(TestCase):
    """TestCase class dedicated to project status workflow viewset."""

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
        url_login = reverse("rest_login")

        cls.manager_general_user_id = 3
        cls.manager_general_user_name = "gestionnaire-svu@mail.tld"
        cls.general_client = Client()
        data_general = {
            "username": cls.manager_general_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.general_client.post(url_login, data_general)

        cls.student_president_user_id = 13
        cls.student_president_user_name = "president-asso-site@mail.tld"
        cls.student_president_client = Client()
        data_student_president = {
            "username": cls.student_president_user_name,
            "password": "motdepasse",
        }
        cls.response = cls.student_president_client.post(url_login, data_student_president)

        cls.project = Project.objects.get(pk=2)

    def _url(self, action_name: str, pk: int | None = None) -> str:
        """Builds dynamic url for each action"""
        target_pk = pk or self.project.pk
        return reverse(f"project_workflow_{action_name}", kwargs={"pk": target_pk})

    def test_submit_project_bad_request_no_commission(self):
        """
        PATCH /projects/{id}/submit .

        - A student user can submit a project
        - The project must be linked to a commission to be submitted
        """
        ProjectCommissionFund.objects.filter(commission_fund__commission=self.project.commission, project=self.project).delete()

        response = self.student_president_client.post(self._url("submit"), data={}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("no_commission", response.data)
        self.project.refresh_from_db()
        self.assertNotEqual(self.project.project_status, Project.ProjectStatus.PROJECT_PROCESSING)

    def test_submit_project_bad_request_invalid_status_transition(self):
        """
        PATCH /projects/{id}/submit .

        - A student user can submit a project
        - The project must have a consistent status before trying to transition to the new one
        """
        self.project.project_status = Project.ProjectStatus.PROJECT_VALIDATED
        self.project.save(update_fields=["project_status"])

        response = self.student_president_client.post(self._url("submit"), data={}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("status", response.data)

    @patch.object(Project, "can_still_be_edited_by_bearer", return_value=False)
    def test_submit_project_bad_request_past_edition_date(self, mock_can_edit):
        """
        PATCH /projects/{id}/submit .

        - A student user can submit a project
        - The edition date must not be in the past if it's not the first submission of the project
        """
        response = self.student_president_client.post(self._url("submit"), data={}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("past_edition_date", response.data)

    @patch.object(Project, "can_still_be_submitted_by_bearer", return_value=False)
    def test_submit_project_bad_request_past_submission_date(self, mock_can_submit):
        """
        PATCH /projects/{id}/submit .

        - A student user can submit a project
        - The submission date must not be in the past if it's the first submission of the project
        """
        response = self.student_president_client.post(self._url("submit"), data={})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("past_submission_date", response.data)

    @patch(
        "plana.apps.projects.serializers.project.get_missing_documents_names",
        return_value="RIB",
    )
    def test_submit_project_bad_request_missing_documents(self, mock_missing_docs):
        """
        PATCH /projects/{id}/submit .

        - A student user can submit a project
        - There must not be any missing documents to submit the request
        """
        response = self.student_president_client.post(self._url("submit"), data={})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("missing_documents", response.data)

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    @patch("plana.apps.projects.utils.get_missing_documents_names", return_value="")
    def test_submit_project_success(self, mock_missing_docs, mock_send_notif):
        """
        PATCH /projects/{id}/submit .

        - A student user can submit a project
        - The project now has a manual_identifier
        - The project is updated accordingly and a notification is sent
        """
        url = self._url("submit")
        self.project.manual_identifier = None
        self.project.save()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.student_president_client.post(url, data={})

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_PROCESSING)
        self.assertNotEqual(self.project.manual_identifier, None)
        mock_send_notif.assert_called_once()

    def test_reject_project_bad_request_missing_or_blank_comment(self):
        """
        PATCH /projects/{id}/reject .

        - A manager user can reject a project
        - A comment must be given, and it must not be blank or whitespaces
        """
        self.project.project_status = Project.ProjectStatus.PROJECT_PROCESSING
        self.project.save(update_fields=["project_status"])

        for payload in [{}, {"comment": "   "}]:
            with self.subTest(payload=payload):
                response = self.general_client.post(self._url("reject"), data=payload)
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("comment", response.data)

        self.assertEqual(ProjectComment.objects.filter(project=self.project).count(), 0)

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_reject_project_success(self, mock_send_notif):
        """
        PATCH /projects/{id}/reject .

        - A manager user can reject a project
        - A comment must be given, and it must not be blank or whitespaces
        - The project is updated accordingly
        - A project comment is created with the given text
        - A notification is sent
        """
        self.project.project_status = Project.ProjectStatus.PROJECT_PROCESSING
        self.project.save(update_fields=["project_status"])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.general_client.post(self._url("reject"), data={"comment": "Project rejected."})

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_REJECTED)
        self.assertTrue(ProjectComment.objects.filter(project=self.project, text="Please rejected.", is_visible=True).exists())
        mock_send_notif.assert_called_once()

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_validate_project_success(self, mock_send_notif):
        """
        PATCH /projects/{id}/validate .

        - A manager user can validate a project
        - The project is updated accordingly and a notification is sent
        """
        self.project.project_status = Project.ProjectStatus.PROJECT_PROCESSING
        self.project.save(update_fields=["project_status"])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.general_client.post(self._url("validate"), data={})

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_VALIDATED)
        self.assertEqual(ProjectComment.objects.filter(project=self.project).count(), 0)
        mock_send_notif.assert_called_once()

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_return_project_success(self, mock_send_notif):
        """
        PATCH /projects/{id}/return .

        - A manager user can return a project
        - A comment must be given, and it must not be blank or whitespaces
        - The project is updated accordingly
        - A project comment is created with the given text
        - A notification is sent
        """
        self.project.project_status = Project.ProjectStatus.PROJECT_PROCESSING
        self.project.save(update_fields=["project_status"])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.general_client.post(self._url("return_project"), data={"comment": "Please update some data."})

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_DRAFT_PROCESSED)
        self.assertTrue(ProjectComment.objects.filter(project=self.project, text="Please update some data.", is_visible=True).exists())
        mock_send_notif.assert_called_once()

    @patch("plana.apps.projects.utils.send_project_status_update_notification")
    def test_retake_project_success(self, mock_send_notif):
        """
        PATCH /projects/{id}/retake .

        - A manager user can retake a project
        - The project is updated accordingly
        - No notification is sent
        """
        self.project.project_status = Project.ProjectStatus.PROJECT_DRAFT_PROCESSED
        self.project.save(update_fields=["project_status"])

        with self.captureOnCommitCallbacks(execute=True):
            response = self.general_client.post(self._url("retake_project"), data={})

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_status, Project.ProjectStatus.PROJECT_PROCESSING)
        self.assertEqual(ProjectComment.objects.filter(project=self.project).count(), 0)
        mock_send_notif.assert_not_called()
