
from django.db.models import Q

from rest_framework import generics
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.audit.services import log_action
from config.api import AppError

from .models import User
from .serializers import AdminUserSerializer, UserProfileSerializer


class LoginAPIView(TokenObtainPairView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)

        if response.status_code == 200:
            user = User.objects.filter(
                username=request.data.get("username"),
            ).first()

            if user is not None:
                response.data["user"] = UserProfileSerializer(user).data

                log_action(
                    action="auth.login",
                    instance=user,
                    user=user,
                    request=request,
                )

        return response


class LogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh = request.data.get("refresh")

        if not refresh:
            raise AppError(
                "validation_error",
                "Передайте refresh-токен.",
                400,
            )

        try:
            token = RefreshToken(refresh)

            if str(token.get("user_id")) != str(request.user.pk):
                raise AppError("forbidden", "Чужой токен.", 403)

            token.blacklist()
        except TokenError:
            raise AppError(
                "validation_error",
                "Refresh-токен недействителен.",
                400,
            )

        log_action(
            action="auth.logout",
            instance=request.user,
            request=request,
        )

        return Response(status=205)


class CurrentUserAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserProfileSerializer(request.user)
        return Response(serializer.data)


class UserListCreateAPIView(generics.ListCreateAPIView):
    serializer_class = AdminUserSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        queryset = User.objects.all().order_by("-date_joined")

        search = self.request.query_params.get("search", "").strip()
        role = self.request.query_params.get("role", "").strip()
        is_active = self.request.query_params.get("is_active", "").strip()

        if search:
            queryset = queryset.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
            )

        if role in User.Role.values:
            queryset = queryset.filter(role=role)
        elif role:
            queryset = queryset.none()

        if is_active in ("true", "false"):
            queryset = queryset.filter(is_active=(is_active == "true"))

        return queryset


class UserDetailAPIView(generics.RetrieveUpdateDestroyAPIView):
    queryset = User.objects.all()
    serializer_class = AdminUserSerializer
    permission_classes = [IsAuthenticated]