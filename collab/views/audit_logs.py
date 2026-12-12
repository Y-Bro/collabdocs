from rest_framework import viewsets
from rest_framework.exceptions import ValidationError

from collab.api import EnvelopeMixin, date_param, uuid_param
from collab.models import AuditLog
from collab.serializers import AuditLogSerializer


class AuditLogViewSet(EnvelopeMixin, viewsets.ReadOnlyModelViewSet):
    """Audit logs are written by the system, so the API only reads them."""

    queryset = AuditLog.objects.select_related("actor").order_by("-timestamp")
    serializer_class = AuditLogSerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset

        actor_id = uuid_param(self.request, "actor")
        start = date_param(self.request, "start_date")
        end = date_param(self.request, "end_date")
        if start and end and start > end:
            raise ValidationError({"start_date": "Must not be after end_date."})

        if actor_id:
            queryset = queryset.filter(actor_id=actor_id)
        if start:
            queryset = queryset.filter(timestamp__date__gte=start)
        if end:
            queryset = queryset.filter(timestamp__date__lte=end)
        return queryset
