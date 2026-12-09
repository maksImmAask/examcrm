from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.users.models import User


class StudyGroupPermission(BasePermission):
    def has_permission(self, request, view):
        user = request.user

        if not user or not user.is_authenticated or not user.is_active:
            return False

        if user.role == User.Role.ADMIN:
            return True

        if user.role in [User.Role.TEACHER, User.Role.STUDENT]:
            return request.method in SAFE_METHODS

        return False

    def has_object_permission(self, request, view, obj):
        user = request.user

        if user.role == User.Role.ADMIN:
            return True

        if request.method not in SAFE_METHODS:
            return False

        if user.role == User.Role.TEACHER:
            return (
                obj.teacher_id == user.id
                or obj.teachers.filter(pk=user.pk).exists()
            )

        if user.role == User.Role.STUDENT:
            return obj.students.filter(pk=user.pk).exists()

        return False