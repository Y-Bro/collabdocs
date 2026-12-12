"""Writes an AuditLog entry every time a Document is created or updated.

The signals run inside whatever transaction saved the document, so the log is
committed or rolled back together with the change it records.
"""

from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from collab.models import AuditLog, Document


@receiver(pre_save, sender=Document)
def remember_if_adding(sender, instance, **kwargs):
    # Django sets _state.adding to False *before* post_save fires,
    # so the value has to be captured here.
    instance._was_adding = instance._state.adding


@receiver(post_save, sender=Document)
def write_document_audit_log(sender, instance, **kwargs):
    action = (
        AuditLog.Action.CREATED if instance._was_adding else AuditLog.Action.UPDATED
    )
    AuditLog.objects.create(
        actor=instance.created_by,
        action=action,
        model_name=sender.__name__,
        object_id=str(instance.pk),
    )
