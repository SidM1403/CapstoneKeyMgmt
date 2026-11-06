"""Signal subscribers queuing async similarity checks upon deliverable commits."""

from django.dispatch import receiver

from apps.milestones.signals import deliverable_version_submitted
from apps.similarity.services import queue_similarity_check


@receiver(deliverable_version_submitted)
def handle_deliverable_version_submitted(sender, version_id, institution_id, **kwargs) -> None:
    """Enqueues a similarity check whenever a new deliverable version is committed."""
    queue_similarity_check(
        deliverable_version_id=version_id,
        institution_id=institution_id,
    )
