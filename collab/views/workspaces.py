from django.db import transaction
from django.db.models import Count
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from collab.api import EnvelopeMixin, insert_unique, simulate_failure
from collab.models import Comment, Document, Workspace, WorkspaceMember
from collab.serializers import WorkspaceMemberSerializer, WorkspaceSerializer


class WorkspaceViewSet(EnvelopeMixin, viewsets.ModelViewSet):
    queryset = (
        Workspace.objects.select_related("owner")
        .annotate(member_count=Count("members"))
        .order_by("created_at")
    )
    serializer_class = WorkspaceSerializer
    http_method_names = ["get", "post", "head", "options"]

    def create(self, request, *args, **kwargs):
        """Create the workspace and its admin membership, or neither."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            workspace = serializer.save()
            WorkspaceMember.objects.create(
                workspace=workspace,
                user=workspace.owner,
                role=WorkspaceMember.Role.ADMIN,
            )
            simulate_failure(request)

        workspace.member_count = 1
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get", "post"])
    def members(self, request, pk=None):
        workspace = self.get_object()
        if request.method == "POST":
            return self._add_member(request, workspace)

        members = WorkspaceMember.objects.filter(workspace=workspace).select_related(
            "user"
        )
        return Response(WorkspaceMemberSerializer(members, many=True).data)

    def _add_member(self, request, workspace):
        serializer = WorkspaceMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        insert_unique(
            lambda: serializer.save(workspace=workspace),
            "This user is already a member of the workspace.",
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(detail=True)
    def summary(self, request, pk=None):
        workspace = self.get_object()
        counts = Workspace.objects.filter(pk=workspace.pk).aggregate(
            document_count=Count("documents", distinct=True),
            member_count=Count("members", distinct=True),
        )
        document_ids = Document.objects.filter(workspace=workspace).values_list(
            "id", flat=True
        )
        comments = Comment.objects.filter(document_id__in=document_ids).aggregate(
            comment_count=Count("id")
        )
        return Response(
            {"workspace": workspace.id, "name": workspace.name, **counts, **comments}
        )
