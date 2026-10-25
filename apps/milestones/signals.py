"""Signals emitted after milestone and deliverable lifecycle commits."""

from django.dispatch import Signal

# Sent inside transaction.on_commit with kwargs: version_id (UUID), institution_id (UUID).
deliverable_version_submitted = Signal()
