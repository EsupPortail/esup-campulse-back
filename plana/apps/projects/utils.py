"""Utils file for projects app"""

from django.db import models, transaction

from plana.apps.documents.models import Document
from plana.apps.projects.models import ProjectComment, Project
from plana.apps.projects.notifications import send_project_status_update_notification


def apply_project_workflow_transition(request, project_obj, new_status, comment, needs_id=False):
    with transaction.atomic():
        # Save new status + manual identifier if needed
        if needs_id:
            project_obj.apply_manual_identifier()
        project_obj.project_status = new_status
        project_obj.save(update_fields=["project_status"])

        # Create mandatory comment
        if comment:
            ProjectComment.objects.create(
                text=comment,
                is_visible=True,
                user=request.user,
                project=project_obj
            )

        # Send notification email (only when all actions done)
        transaction.on_commit(
            lambda: send_project_status_update_notification(request=request, project_obj=project_obj)
        )


def get_missing_documents_names(project: Project, new_project_status: str):
    document_process_types = (
        ["DOCUMENT_PROJECT"]
        if new_project_status in Project.ProjectStatus.get_email_project_processing_project_statuses()
        else ["DOCUMENT_PROJECT_REVIEW"]
        if new_project_status in Project.ProjectStatus.get_email_review_processing_project_statuses()
        else []
    )

    missing_documents = list(
        Document.objects.filter(
            models.Q(process_type__in=document_process_types)
            & (
                models.Q(is_required_in_process=True, fund_id=None)
                | models.Q(
                    is_required_in_process=True,
                    fund__commissionfund__projectcommissionfund__project_id=project.id,
                )
            )
        ).exclude(documentupload__project=project)
    )
    return ", ".join(str(item) for item in missing_documents)
