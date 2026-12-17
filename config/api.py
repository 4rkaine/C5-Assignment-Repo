from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts import views as account_views
from audit.views import AuditEventViewSet
from centers.views import CenterViewSet
from catalog.views import ProcedureViewSet, ReportTemplateViewSet
from orders.views import OrderViewSet
from patients.views import PatientViewSet
from sharing.views import ShareLinkViewSet

router = DefaultRouter()
router.register("centers", CenterViewSet, basename="center")
router.register("patients", PatientViewSet, basename="patient")
router.register("procedures", ProcedureViewSet, basename="procedure")
router.register("report-templates", ReportTemplateViewSet, basename="report-template")
router.register("orders", OrderViewSet, basename="order")
router.register("share-links", ShareLinkViewSet, basename="share-link")
router.register("audit-events", AuditEventViewSet, basename="audit-event")

router.register("radiologists", account_views.RadiologistViewSet, basename="radiologist")

urlpatterns = [
    path("auth/otp/request/", account_views.OTPRequestView.as_view()),
    path("auth/otp/verify/", account_views.OTPVerifyView.as_view()),
    path("auth/logout/", account_views.LogoutView.as_view()),
    path("auth/me/", account_views.MeView.as_view()),
    path("orders/<int:order_id>/report/", include("reporting.urls")),
    path("", include(router.urls)),
]
