from django.db import transaction
from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from collab.api import EnvelopeMixin, simulate_failure, uuid_param
from collab.models import Document, DocumentVersion, Tag, WorkspaceMember
from collab.serializers import (
    AddTagsSerializer,
    DocumentSerializer,
    DocumentUpdateSerializer,
    DocumentVersionSerializer,
)


def require_editor(workspace_id, user):
    """Only admins and editors of the workspace may write its documents."""
    try:
        membership = WorkspaceMember.objects.get(workspace_id=workspace_id, user=user)
    except WorkspaceMember.DoesNotExist as exc:
        raise PermissionDenied(
            "Only members of this workspace can edit its documents."
        ) from exc
    if membership.role == WorkspaceMember.Role.VIEWER:
        raise PermissionDenied("Viewers cannot create or edit documents.")


def save_version(document, user):
    """Snapshot the content. Call inside the transaction that saved the document."""
    version_number = document.versions.count() + 1
    return DocumentVersion.objects.create(
        document=document,
        content=document.content,
        version_number=version_number,
        saved_by=user,
    )


def filter_documents(queryset, request):
    """Apply ?workspace=, ?status=, ?tag= and ?search= to the document list."""
    workspace_id = uuid_param(request, "workspace")
    if workspace_id:
        queryset = queryset.filter(workspace_id=workspace_id)

    status_param = request.query_params.get("status")
    if status_param:
        statuses = status_param.split(",")
        if any(value not in Document.Status.values for value in statuses):
            allowed = ", ".join(Document.Status.values)
            raise ValidationError(
                {"status": f"Invalid status '{status_param}'. Allowed: {allowed}"}
            )
        queryset = queryset.filter(status__in=statuses)

    tag = request.query_params.get("tag")
    if tag:
        queryset = queryset.filter(tags__name__iexact=tag)

    search = request.query_params.get("search")
    if search:
        queryset = queryset.filter(
            Q(title__icontains=search) | Q(content__icontains=search)
        )

    return queryset.distinct()


class DocumentViewSet(EnvelopeMixin, viewsets.ModelViewSet):
    queryset = Document.objects.select_related(
        "workspace", "created_by"
    ).prefetch_related("tags")
    serializer_class = DocumentSerializer
    # No PATCH or DELETE: every content change must go through update().
    http_method_names = ["get", "post", "put", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "list":
            return filter_documents(queryset, self.request)
        return queryset

    def create(self, request, *args, **kwargs):
        """Save the document, its audit log and version 1 in one transaction."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        author = serializer.validated_data["created_by"]

        with transaction.atomic():
            require_editor(serializer.validated_data["workspace"].id, author)
            document = serializer.save()
            save_version(document, author)
            simulate_failure(request)

        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        """Save the change, its audit log and a new version in one transaction."""
        with transaction.atomic():
            # Lock the row so two saves cannot compute the same version number.
            document = get_object_or_404(
                Document.objects.select_for_update(), pk=kwargs["pk"]
            )
            serializer = DocumentUpdateSerializer(document, data=request.data)
            serializer.is_valid(raise_exception=True)
            editor = serializer.validated_data["saved_by"]
            require_editor(document.workspace_id, editor)
            serializer.save()
            save_version(document, editor)
            simulate_failure(request)

        return Response(self._serialize(document.pk))

    def _serialize(self, pk):
        """Re-read a document with its related data after a write."""
        return DocumentSerializer(self.get_queryset().get(pk=pk)).data

    @action(detail=True)
    def versions(self, request, pk=None):
        document = self.get_object()
        versions = (
            DocumentVersion.objects.filter(document=document)
            .select_related("saved_by")
            .order_by("version_number")
        )
        return Response(DocumentVersionSerializer(versions, many=True).data)

    @action(detail=True)
    def stats(self, request, pk=None):
        document = self.get_object()
        # distinct=True: joining versions and comments multiplies the rows.
        counts = Document.objects.filter(pk=document.pk).aggregate(
            version_count=Count("versions", distinct=True),
            comment_count=Count("comments", distinct=True),
            contributor_count=Count("versions__saved_by", distinct=True),
        )
        return Response({"document": document.id, "title": document.title, **counts})

    @action(detail=True, methods=["post"])
    def tags(self, request, pk=None):
        document = self.get_object()
        serializer = AddTagsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tag_ids = serializer.validated_data["tag_ids"]

        found = set(Tag.objects.filter(id__in=tag_ids).values_list("id", flat=True))
        missing = [str(tag_id) for tag_id in tag_ids if tag_id not in found]
        if missing:
            raise NotFound(f"Tag not found: {', '.join(missing)}")

        document.tags.add(*found)
        return Response(self._serialize(document.pk))
