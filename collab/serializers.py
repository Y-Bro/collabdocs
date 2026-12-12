import re

from rest_framework import serializers

from collab.models import (
    AuditLog,
    Comment,
    Document,
    DocumentVersion,
    Tag,
    User,
    Workspace,
    WorkspaceMember,
)

EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PHONE_PATTERN = re.compile(r"\+?\d{7,14}")


class UserSerializer(serializers.ModelSerializer):
    full_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "phone",
            "created_at",
        ]
        # No unique validators: the database enforces uniqueness,
        # so a duplicate can be reported as 409 instead of 400.
        extra_kwargs = {"email": {"validators": []}, "phone": {"validators": []}}

    def get_full_name(self, user):
        return user.full_name

    def validate_email(self, value):
        email = value.lower()
        if not EMAIL_PATTERN.fullmatch(email):
            raise serializers.ValidationError("Enter a valid email address.")
        return email

    def validate_phone(self, value):
        if not PHONE_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "Use 7 to 14 digits, optionally starting with +."
            )
        return value


class WorkspaceSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Workspace
        fields = ["id", "name", "owner", "is_active", "member_count", "created_at"]


class WorkspaceMemberSerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), write_only=True
    )
    user_detail = UserSerializer(source="user", read_only=True)

    class Meta:
        model = WorkspaceMember
        fields = ["id", "workspace", "user", "user_detail", "role", "joined_at"]
        read_only_fields = ["workspace"]
        # A duplicate member must reach the database and come back as 409.
        validators = []


class DocumentSerializer(serializers.ModelSerializer):
    workspace_name = serializers.CharField(source="workspace.name", read_only=True)
    created_by_name = serializers.SerializerMethodField()
    tag_names = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "title",
            "content",
            "status",
            "workspace",
            "workspace_name",
            "created_by",
            "created_by_name",
            "tag_names",
            "updated_at",
        ]
        extra_kwargs = {"created_by": {"required": True, "allow_null": False}}

    def get_created_by_name(self, document):
        return document.created_by.full_name if document.created_by else None

    def get_tag_names(self, document):
        return [tag.name for tag in document.tags.all()]

    def validate_workspace(self, workspace):
        if not workspace.is_active:
            raise serializers.ValidationError("This workspace is not active.")
        return workspace


class DocumentUpdateSerializer(serializers.ModelSerializer):
    saved_by = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), write_only=True
    )

    class Meta:
        model = Document
        fields = ["title", "content", "status", "saved_by"]

    def update(self, instance, validated_data):
        # saved_by belongs to the new version, not to the document itself.
        changes = {k: v for k, v in validated_data.items() if k != "saved_by"}
        return super().update(instance, changes)


class DocumentVersionSerializer(serializers.ModelSerializer):
    saved_by_name = serializers.SerializerMethodField()

    class Meta:
        model = DocumentVersion
        fields = [
            "id",
            "document",
            "version_number",
            "content",
            "saved_by",
            "saved_by_name",
            "saved_at",
        ]

    def get_saved_by_name(self, version):
        return version.saved_by.full_name if version.saved_by else None


class AddTagsSerializer(serializers.Serializer):
    tag_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)

    def validate_tag_ids(self, value):
        return list(dict.fromkeys(value))  # drop duplicates, keep order


class CommentSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    replies = serializers.SerializerMethodField()

    class Meta:
        model = Comment
        fields = [
            "id",
            "document",
            "author",
            "author_name",
            "content",
            "parent",
            "replies",
            "created_at",
        ]
        extra_kwargs = {"author": {"required": True, "allow_null": False}}

    def get_author_name(self, comment):
        return comment.author.full_name if comment.author else None

    def get_replies(self, comment):
        # The list view passes every reply in `children`, so a whole thread
        # costs one query. Other views fall back to querying per comment.
        children = self.context.get("children")
        if children is None:
            replies = comment.replies.select_related("author")
        else:
            replies = children.get(comment.id, [])
        return CommentSerializer(replies, many=True, context=self.context).data

    def validate(self, attrs):
        parent = attrs.get("parent")
        if parent and parent.document_id != attrs["document"].id:
            raise serializers.ValidationError(
                {"parent": "The parent comment belongs to a different document."}
            )
        return attrs


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ["id", "name"]
        extra_kwargs = {"name": {"validators": []}}  # duplicate -> 409

    def validate_name(self, value):
        return value.lower()


class AuditLogSerializer(serializers.ModelSerializer):
    actor_name = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor",
            "actor_name",
            "action",
            "model_name",
            "object_id",
            "timestamp",
        ]

    def get_actor_name(self, log):
        return log.actor.full_name if log.actor else None
