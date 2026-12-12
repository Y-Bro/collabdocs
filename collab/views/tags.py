from rest_framework import viewsets

from collab.api import EnvelopeMixin, insert_unique
from collab.models import Tag
from collab.serializers import TagSerializer


class TagViewSet(EnvelopeMixin, viewsets.ModelViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        insert_unique(serializer.save, "A tag with this name already exists.")
