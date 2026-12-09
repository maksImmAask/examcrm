from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.users.models import User


class QuestionPermission(BasePermission):

    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        if user.role == User.Role.ADMIN:
            return request.method in SAFE_METHODS

        if user.role == User.Role.TEACHER:
            return True

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user

        if user.role == User.Role.ADMIN:
            return request.method in SAFE_METHODS

        if user.role == User.Role.TEACHER:
            return obj.teacher_id == user.id

        return False