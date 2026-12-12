from rest_framework.routers import DefaultRouter

from collab import views

router = DefaultRouter()
router.register("users", views.UserViewSet)
router.register("workspaces", views.WorkspaceViewSet)
router.register("documents", views.DocumentViewSet)
router.register("comments", views.CommentViewSet)
router.register("tags", views.TagViewSet)
router.register("audit-logs", views.AuditLogViewSet, basename="audit-log")

urlpatterns = router.urls
