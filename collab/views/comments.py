from collections import defaultdict

from rest_framework import viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from collab.api import EnvelopeMixin, uuid_param
from collab.models import Comment, Document
from collab.serializers import CommentSerializer


class CommentViewSet(EnvelopeMixin, viewsets.ModelViewSet):
    queryset = Comment.objects.select_related("author", "document")
    serializer_class = CommentSerializer
    http_method_names = ["get", "post", "head", "options"]

    def list(self, request, *args, **kwargs):
        """Top-level comments of one document, each with its replies nested."""
        document_id = uuid_param(request, "document")
        if document_id is None:
            raise ValidationError({"document": "This query parameter is required."})
        try:
            document = Document.objects.get(pk=document_id)
        except Document.DoesNotExist as exc:
            raise NotFound("Document not found.") from exc

        comments = list(
            self.get_queryset().filter(document=document).order_by("created_at")
        )
        children = defaultdict(list)
        for comment in comments:
            if comment.parent_id:
                children[comment.parent_id].append(comment)

        top_level = [comment for comment in comments if comment.parent_id is None]
        context = {**self.get_serializer_context(), "children": children}
        return Response(CommentSerializer(top_level, many=True, context=context).data)
