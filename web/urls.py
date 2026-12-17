from django.urls import path

from . import views as v

urlpatterns = [
    path("", v.login_page, name="login"),
    path("login/verify/", v.verify_page, name="verify"),
    path("logout/", v.logout_view, name="logout"),
    path("orders/", v.orders_list, name="orders"),
    path("orders/new/", v.order_new, name="order-new"),
    path("orders/<int:order_id>/", v.order_detail, name="order-detail"),
    path("orders/<int:order_id>/assign/", v.order_assign, name="order-assign"),
    path("orders/<int:order_id>/cancel/", v.order_cancel, name="order-cancel"),
    path("orders/<int:order_id>/share/", v.share_create, name="share-create"),
    path("orders/<int:order_id>/share/<int:link_id>/revoke/", v.share_revoke, name="share-revoke"),
    path("orders/<int:order_id>/report/", v.order_report, name="order-report"),
    path("orders/<int:order_id>/report/versions/<int:number>/", v.report_version, name="report-version"),
    path("patients/", v.patients_list, name="patients"),
    path("patients/new/", v.patient_new, name="patient-new"),
    path("patients/<int:patient_id>/", v.patient_detail, name="patient-detail"),
    path("patients/<int:patient_id>/edit/", v.patient_edit, name="patient-edit"),
]
