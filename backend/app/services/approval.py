from __future__ import annotations

from app.models import Project


def invalidate_approval_if_needed(project: Project) -> None:
    """Reset APPROVED project status back to DRAFT when BoM or pricing is mutated."""
    if project.status == "APPROVED":
        project.status = "DRAFT"
        project.approved_by = None
        project.approved_at = None
