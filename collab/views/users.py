from rest_framework import viewsets

from collab.api import EnvelopeMixin, insert_unique
from collab.models import User
from collab.serializers import UserSerializer


class UserViewSet(EnvelopeMixin, viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        insert_unique(serializer.save, "A user with this email or phone already exists.")
