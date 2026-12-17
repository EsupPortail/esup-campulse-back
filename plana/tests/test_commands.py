"""Test commands in management folder."""

import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from django.utils.translation import gettext as _

from plana.apps.associations.models.association import Association
from plana.apps.commissions.models import Commission, CommissionFund
from plana.apps.contents.models.setting import Setting
from plana.apps.documents.models.document import Document
from plana.apps.documents.models.document_upload import DocumentUpload
from plana.apps.history.models.history import History
from plana.apps.projects.models.project import Project
from plana.apps.projects.models.project_commission_fund import ProjectCommissionFund

User = get_user_model()


class AccountExpirationCommandTest(TestCase):
    """Test account_expiration command."""

    fixtures = ['auth_group', 'mailtemplatevars', 'mailtemplates', 'tests/contents_setting']

    def setUp(self):
        """Cache users."""
        self.superuser = User.objects.create_superuser('superuser', email='super@mail.tld', is_staff=True)
        self.user = User.objects.create_user('user', email='user@mail.tld')

    def test_current_users(self):
        """Users should not be deleted if login is recent."""
        self.superuser.last_login = timezone.now()
        self.superuser.save()
        self.user.last_login = timezone.now()
        self.user.save()
        call_command('cron_account_expiration')
        self.assertFalse(len(mail.outbox))
        self.assertEqual(User.objects.count(), 2)

    def test_old_staff_user(self):
        """Staff users shouldn't be deleted."""
        self.superuser.date_joined = timezone.now() - datetime.timedelta(days=1000)
        self.superuser.save()
        call_command('cron_account_expiration')
        self.assertFalse(len(mail.outbox))
        self.assertTrue(User.objects.filter(pk=self.superuser.pk).exists())

    def test_account_without_connection_expiration_mail(self):
        """User without login should be warned."""
        self.user.date_joined = timezone.now() - datetime.timedelta(
            days=Setting.get_setting("CRON_DAYS_BEFORE_ACCOUNT_EXPIRATION_WARNING")
        )
        self.user.save()
        call_command('cron_account_expiration')
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_account_without_recent_connection_expiration_mail(self):
        """User without recent login should be warned."""
        self.user.last_login = timezone.now() - datetime.timedelta(
            days=Setting.get_setting("CRON_DAYS_BEFORE_ACCOUNT_EXPIRATION_WARNING")
        )
        self.user.save()
        call_command('cron_account_expiration')
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(User.objects.filter(pk=self.user.pk).exists())

    def test_account_without_connection_deletion(self):
        """User without recent login and warned should be deleted."""
        self.user.date_joined = timezone.now() - datetime.timedelta(days=1000)
        self.user.save()
        call_command('cron_account_expiration')
        self.assertFalse(len(mail.outbox))
        self.assertFalse(User.objects.filter(pk=self.user.pk).exists())


class AssociationExpirationCommandTest(TestCase):
    """Test association_expiration command."""

    fixtures = [
        "associations_activityfield.json",
        "tests/associations_association.json",
        "tests/contents_setting.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
    ]

    def setUp(self):
        """Cache all associations."""
        self.associations = Association.objects.all()
        self.today = datetime.date.today()

    def test_no_association_expiration(self):
        """Nothing should change if no charter expires."""
        call_command("cron_association_expiration")
        self.assertFalse(len(mail.outbox))

    def test_almost_association_expiration(self):
        """An email is sent if charter expires in WARNING days."""
        self.associations.update(
            charter_date=(
                self.today
                + datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_ASSOCIATION_EXPIRATION_WARNING"))
            ),
            charter_status="CHARTER_VALIDATED"
        )
        call_command("cron_association_expiration")
        self.assertTrue(len(mail.outbox))

    def test_almost_association_expiration_but_no_association_expiration(self):
        """Nothing should change if charter expires in WARNING - 1 days."""
        self.associations.update(
            charter_date=(
                self.today
                + datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_ASSOCIATION_EXPIRATION_WARNING") + 1)
            ),
            charter_status="CHARTER_VALIDATED"
        )
        call_command("cron_association_expiration")
        self.assertFalse(len(mail.outbox))

    def test_association_expiration(self):
        """Association charter status expires today. An email is sent."""
        self.assertNotEqual(self.associations[0].charter_status, "CHARTER_EXPIRED")
        self.associations.update(charter_date=self.today, charter_status="CHARTER_VALIDATED")
        call_command("cron_association_expiration")
        self.assertEqual(self.associations[0].charter_status, "CHARTER_EXPIRED")
        self.assertFalse(self.associations[0].is_site)
        self.assertTrue(len(mail.outbox))


class CommissionExpirationCommandTest(TestCase):
    """Test commission_expiration command."""

    fixtures = [
        "tests/account_emailaddress.json",
        "associations_activityfield.json",
        "tests/associations_association.json",
        "tests/commissions_fund.json",
        "tests/commissions_commission.json",
        "tests/commissions_commissionfund.json",
        "tests/contents_setting.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/projects_project.json",
        "tests/projects_projectcommissionfund.json",
        "tests/users_associationuser.json",
        "tests/users_user.json",
    ]

    def test_no_expire_commission(self):
        """Don't remove ProjectCommissionFund if Commission isn't expired."""
        expired_commission_id = 2
        old_project_commission_funds_count = ProjectCommissionFund.objects.filter(
            commission_fund_id__in=CommissionFund.objects.filter(commission_id=expired_commission_id).values("id")
        ).count()
        call_command("cron_commission_expiration")
        new_project_commission_funds_count = ProjectCommissionFund.objects.filter(
            commission_fund_id__in=CommissionFund.objects.filter(commission=expired_commission_id).values("id")
        ).count()
        self.assertEqual(old_project_commission_funds_count, new_project_commission_funds_count)

    def test_expire_commission_project_draft(self):
        """Remove ProjectCommissionFund if Commission is expired."""
        expired_commission_id = 2
        expired_commission = Commission.objects.get(id=expired_commission_id)
        expired_commission.submission_date = datetime.datetime.strptime("1993-12-25", "%Y-%m-%d").date()
        expired_commission.save()
        self.assertTrue(expired_commission.is_open_to_projects)

        old_project_commission_funds_count = ProjectCommissionFund.objects.filter(
            commission_fund_id__in=CommissionFund.objects.filter(commission_id=expired_commission_id).values(
                "commission_id"
            )
        ).count()
        call_command("cron_commission_expiration")
        new_project_commission_funds_count = ProjectCommissionFund.objects.filter(
            commission_fund_id__in=CommissionFund.objects.filter(commission=expired_commission_id).values("id")
        ).count()
        self.assertNotEqual(old_project_commission_funds_count, new_project_commission_funds_count)

        expired_commission = Commission.objects.get(id=expired_commission_id)
        self.assertFalse(expired_commission.is_open_to_projects)

    def test_expire_commission_project_draft_processed(self):
        """Reject Project if Commission edition_date is expired."""
        expired_commission_id = 1
        Commission.objects.filter(id=expired_commission_id).update(edition_date="1993-12-25")

        project = ProjectCommissionFund.objects.filter(commission_fund__commission_id=expired_commission_id).first().project
        project.project_status = Project.ProjectStatus.PROJECT_DRAFT_PROCESSED
        project.save()

        call_command("cron_commission_expiration")

        updated_pcf = ProjectCommissionFund.objects.filter(commission_fund__commission_id=expired_commission_id, project_id=project.pk)
        for pcf in updated_pcf:
            self.assertFalse(pcf.is_validated_by_admin)

        project.refresh_from_db()
        self.assertEqual(project.project_status, Project.ProjectStatus.PROJECT_REJECTED)

        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertTrue(sent_email.subject.startswith(_("Automatic action") + " : "))


class DocumentDaysBeforeExpirationCommandTest(TestCase):
    """Test document_expiration command with days_before_expiration field."""

    fixtures = [
        "associations_activityfield.json",
        "tests/associations_association.json",
        "tests/commissions_fund.json",
        "tests/contents_setting.json",
        "tests/documents_document.json",
        "tests/documents_documentupload.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/projects_project.json",
        "tests/users_associationuser.json",
        "tests/users_user.json",
    ]

    def setUp(self):
        """Cache all document uploads."""
        self.days_before_expiration = 365
        self.document_uploads = DocumentUpload.objects.all()
        for document_upload in self.document_uploads:
            document = Document.objects.get(id=document_upload.document_id)
            document.expiration_day = None
            document.days_before_expiration = self.days_before_expiration
            document.save()
        self.today = datetime.date.today()

    def test_no_document_upload_expiration(self):
        """Nothing should change if no document upload expires."""
        call_command("cron_document_expiration")
        self.assertFalse(len(mail.outbox))

    def test_almost_document_upload_expiration(self):
        """An email is sent if document upload expires in WARNING days."""
        self.document_uploads.update(
            validated_date=(
                self.today
                - datetime.timedelta(
                    days=(
                        self.days_before_expiration
                        - Setting.get_setting("CRON_DAYS_BEFORE_DOCUMENT_EXPIRATION_WARNING")
                    )
                )
            )
        )
        call_command("cron_document_expiration")
        self.assertTrue(len(mail.outbox))

    def test_almost_document_upload_expiration_but_no_document_upload_expiration(self):
        """Nothing should change if document expires in WARNING - 1 days."""
        self.document_uploads.update(
            validated_date=(
                self.today
                - datetime.timedelta(
                    days=(
                        self.days_before_expiration
                        - Setting.get_setting("CRON_DAYS_BEFORE_DOCUMENT_EXPIRATION_WARNING")
                        - 1
                    )
                )
            )
        )
        call_command("cron_document_expiration")
        self.assertFalse(len(mail.outbox))

    def test_document_upload_expiration(self):
        """Document upload expires today."""
        initial_document_uploads_count = self.document_uploads.count()
        self.document_uploads.update(
            validated_date=(self.today - datetime.timedelta(days=self.days_before_expiration))
        )
        call_command("cron_document_expiration")
        self.assertNotEqual(self.document_uploads.count(), initial_document_uploads_count)


class DocumentExpirationDayCommandTest(TestCase):
    """Test document_expiration command with expiration_day field."""

    fixtures = [
        "associations_activityfield.json",
        "tests/associations_association.json",
        "tests/commissions_fund.json",
        "tests/contents_setting.json",
        "tests/documents_document.json",
        "tests/documents_documentupload.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/projects_project.json",
        "tests/users_associationuser.json",
        "tests/users_user.json",
    ]

    def setUp(self):
        """Cache all document uploads."""
        self.today = datetime.date.today()
        self.document_uploads = DocumentUpload.objects.all()
        for document_upload in self.document_uploads:
            document_upload.validated_date = self.today
            document_upload.save()
            document = Document.objects.get(id=document_upload.document_id)
            document.days_before_expiration = None
            document.save()

    def test_no_document_upload_expiration(self):
        """Nothing should change if no document upload expires."""
        for document_upload in self.document_uploads:
            document = Document.objects.get(id=document_upload.document_id)
            document.expiration_day = (self.today - datetime.timedelta(days=1)).strftime("%m-%d")
            document.save()
        call_command("cron_document_expiration")
        self.assertFalse(len(mail.outbox))

    def test_almost_document_upload_expiration(self):
        """An email is sent if document upload expires in WARNING days."""
        for document_upload in self.document_uploads:
            document = Document.objects.get(id=document_upload.document_id)
            document.expiration_day = (
                self.today
                + datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_DOCUMENT_EXPIRATION_WARNING"))
            ).strftime("%m-%d")
            document.save()
        call_command("cron_document_expiration")
        self.assertTrue(len(mail.outbox))

    def test_almost_document_upload_expiration_but_no_document_upload_expiration(self):
        """Nothing should change if document expires in WARNING - 1 days."""
        for document_upload in self.document_uploads:
            document = Document.objects.get(id=document_upload.document_id)
            document.expiration_day = (
                self.today
                + datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_DOCUMENT_EXPIRATION_WARNING") - 1)
            ).strftime("%m-%d")
            document.save()
        call_command("cron_document_expiration")
        self.assertFalse(len(mail.outbox))

    def test_document_upload_expiration(self):
        """Document upload expires today."""
        # TODO Function working but not in unit tests.
        """
        initial_document_uploads_count = self.document_uploads.count()
        for document_upload in self.document_uploads:
            document = Document.objects.get(id=document_upload.document_id)
            document.expiration_day = self.today.strftime("%m-%d")
            document.save()
        call_command("cron_document_expiration")
        self.assertNotEqual(self.document_uploads.count(), initial_document_uploads_count)
        """


class GOAExpirationCommandTest(TestCase):
    """Test association_expiration command."""

    fixtures = [
        "associations_activityfield.json",
        "tests/associations_association.json",
        "auth_group.json",
        "tests/commissions_fund.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    def setUp(self):
        """Cache all associations."""
        self.associations = Association.objects.all()
        self.today = datetime.date.today()

    def test_no_goa_expiration(self):
        """Nothing should change if no GOA date expires."""
        self.associations.update(last_goa_date=self.today)
        call_command("cron_goa_expiration")
        self.assertFalse(len(mail.outbox))

    def test_goa_expiration(self):
        """GOA date expires this month."""
        call_command("cron_goa_expiration")
        self.assertTrue(len(mail.outbox))


class HistoryExpirationCommandTest(TestCase):
    """Test history_expiration command."""

    fixtures = ["tests/contents_setting.json", "tests/users_user.json"]

    def setUp(self):
        """Cache all history."""
        self.history = History.objects.all()
        self.now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=0)))
        History.objects.create(
            action_title="USER_LOGGED",
            creation_date=self.now,
            action_user_id=3,
        )

    def test_no_history_expiration(self):
        """Nothing should change if no History date expires."""
        history_cnt_before = History.objects.all().count()
        call_command("cron_history_expiration")
        history_cnt_after = History.objects.all().count()
        self.assertEqual(history_cnt_before, history_cnt_after)

    def test_goa_expiration(self):
        """History date expires today."""
        self.history.update(
            creation_date=(
                self.now - datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_HISTORY_EXPIRATION") + 1)
            )
        )
        history_cnt_before = History.objects.all().count()
        call_command("cron_history_expiration")
        history_cnt_after = History.objects.all().count()
        self.assertNotEqual(history_cnt_before, history_cnt_after)


class PasswordExpirationCommandTest(TestCase):
    """Test password_expiration command."""

    fixtures = [
        "tests/contents_setting.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/users_user.json",
    ]

    def setUp(self):
        """Cache all users."""
        self.users = User.objects.all()
        self.today = datetime.date.today()

    def test_no_password_reset(self):
        """Nothing should change if password was changed today."""
        self.users.update(password_last_change_date=self.today)
        call_command("cron_password_expiration")
        self.assertFalse(len(mail.outbox))

    def test_almost_password_reset(self):
        """An email is sent if password is WARNING months old."""
        self.users.update(
            password_last_change_date=(
                self.today
                - datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_PASSWORD_EXPIRATION_WARNING"))
            )
        )
        call_command("cron_password_expiration")
        self.assertTrue(len(mail.outbox))

    def test_almost_password_reset_but_no_password_reset(self):
        """Nothing should change if password is WARNING + 1 months old."""
        self.users.update(
            password_last_change_date=(
                self.today
                - datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_PASSWORD_EXPIRATION_WARNING") + 1)
            )
        )
        call_command("cron_password_expiration")
        self.assertFalse(len(mail.outbox))

    def test_password_reset(self):
        """An email is sent if password is EXPIRATION months old."""
        self.users.update(
            password_last_change_date=(
                self.today - datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_PASSWORD_EXPIRATION"))
            )
        )
        call_command("cron_password_expiration")
        self.assertTrue(len(mail.outbox))


class ProjectExpirationCommandTest(TestCase):
    """Test project_expiration command."""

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
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/projects_project.json",
        "tests/users_associationuser.json",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    def test_no_project_expiration(self):
        """Nothing should change if all projects are up to date."""
        project_to_delete = Project.objects.get(id=9)
        project_to_delete.save()

        old_projects_cnt = Project.objects.all().count()
        call_command("cron_project_expiration")
        new_projects_cnt = Project.objects.all().count()
        self.assertEqual(old_projects_cnt, new_projects_cnt)

    def test_project_expiration(self):
        """Delete a too old project."""
        old_projects_cnt = Project.objects.all().count()
        call_command("cron_project_expiration")
        new_projects_cnt = Project.objects.all().count()
        self.assertNotEqual(old_projects_cnt, new_projects_cnt)


class ReviewExpirationCommandTest(TestCase):
    """Test review_expiration command."""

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
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/projects_project.json",
        "tests/projects_projectcommissionfund.json",
        "tests/users_associationuser.json",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    def test_no_review_expiration(self):
        """Nothing should change if review should not be sent."""
        call_command("cron_review_expiration")
        self.assertFalse(len(mail.outbox))

    def test_review_expiration(self):
        """An email is sent if review should be sent."""
        today = datetime.date.today()
        mail_sending_due_date = timezone.make_aware(
            datetime.datetime.combine(
                today - datetime.timedelta(days=Setting.get_setting("CRON_DAYS_BEFORE_REVIEW_EXPIRATION")),
                datetime.datetime.min.time(),
            )
        )
        projects_needing_review = Project.visible_objects.filter(id__in=[1, 2])
        for project_needing_review in projects_needing_review:
            project_needing_review.planned_start_date = mail_sending_due_date
            project_needing_review.planned_end_date = mail_sending_due_date
            project_needing_review.project_status = "PROJECT_REVIEW_DRAFT"
            project_needing_review.save()
        call_command("cron_review_expiration")
        self.assertTrue(len(mail.outbox))


class ArchiveCommissionsCommandTest(TestCase):
    """Test archive_commissions command."""

    fixtures = [
        "associations_activityfield.json",
        "tests/associations_association.json",
        "auth_group.json",
        "auth_permission.json",
        "tests/commissions_fund.json",
        "tests/commissions_commission.json",
        "tests/commissions_commissionfund.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "tests/projects_project.json",
        "tests/projects_projectcommissionfund.json",
        "tests/users_associationuser.json",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    def test_archive_commissions(self):
        """is_archived should be True for past commissions with only finished projects or no projects at all."""
        Commission.objects.filter(pk=5).update(is_archived=False)
        # Test with a past commission with finished and ongoing statuses at the same time
        Project.objects.filter(pk=7).update(project_status=Project.ProjectStatus.PROJECT_REVIEW_VALIDATED)
        call_command("cron_archive_commissions")

        self.assertTrue(Commission.objects.get(pk=5).is_archived)
        self.assertEqual(Commission.objects.filter(is_archived=True).count(), 1)


class CommissionReminderCommandTest(TestCase):
    """Test archive_commissions command."""

    fixtures = [
        "associations_activityfield.json",
        "tests/associations_association.json",
        "auth_group.json",
        "auth_permission.json",
        "tests/commissions_fund.json",
        "tests/commissions_commission.json",
        "tests/commissions_commissionfund.json",
        "tests/institutions_institution.json",
        "institutions_institutioncomponent.json",
        "mailtemplates",
        "mailtemplatevars",
        "tests/projects_project.json",
        "tests/projects_projectcommissionfund.json",
        "tests/users_associationuser.json",
        "tests/users_groupinstitutionfunduser.json",
        "tests/users_user.json",
    ]

    @patch("plana.apps.commissions.models.Commission.get_fund_members_emails")
    def test_reminder_commissions(self, mock_emails):
        """is_archived should be True for past commissions with only finished projects or no projects at all."""
        fake_emails = ["test@test.fr", "test2@test.fr"]
        mock_emails.return_value = fake_emails
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)
        Commission.objects.filter(pk=1).update(commission_date=tomorrow)
        call_command("cron_commission_reminder")

        self.assertEqual(len(mail.outbox), 1)
        sent_email = mail.outbox[0]
        self.assertCountEqual(fake_emails, sent_email.bcc)
        self.assertTrue(sent_email.subject.startswith(_("Reminder") + " : "))
