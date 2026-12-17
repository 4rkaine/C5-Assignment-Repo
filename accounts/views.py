from django.contrib.auth import login, logout
from rest_framework import mixins, viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import otp, policies
from .models import Role, User
from .serializers import OTPRequestSerializer, OTPVerifySerializer, UserSerializer


class OTPRequestView(APIView):
    """Always 202, whether or not the email has an account."""
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = OTPRequestSerializer

    def post(self, request):
        s = OTPRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        otp.request_code(s.validated_data["email"])
        return Response({"detail": "If the account exists, a code has been sent."}, status=202)


class OTPVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = OTPVerifySerializer

    def post(self, request):
        s = OTPVerifySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = otp.verify_code(s.validated_data["email"], s.validated_data["code"])
        if user is None:
            return Response({"code": "invalid_otp", "detail": "Invalid or expired code."}, status=400)
        login(request._request, user)
        return Response(UserSerializer(user).data)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = None

    def post(self, request):
        logout(request._request)
        return Response(status=204)


class MeView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class RadiologistViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Assignable radiologists (for the assign dropdown)."""
    serializer_class = UserSerializer
    role_map = {"list": policies.MANAGER_ROLES}
    pagination_class = None

    def get_queryset(self):
        qs = User.objects.filter(role=Role.RADIOLOGIST, is_active=True)
        u, center = self.request.user, self.request.query_params.get("center", "")
        if center.isdigit():  # e.g. the assign dropdown for one order's center
            if u.role != Role.ADMIN and int(center) not in u.center_ids:
                return qs.none()
            qs = qs.filter(centers=int(center))
        elif u.role != Role.ADMIN:
            qs = qs.filter(centers__in=u.center_ids).distinct()
        return qs.order_by("email")
