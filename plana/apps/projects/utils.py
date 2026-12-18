"""Utils file for projects app"""

from django.db import models

from plana.apps.documents.models import Document
from plana.apps.projects.models import Project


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
