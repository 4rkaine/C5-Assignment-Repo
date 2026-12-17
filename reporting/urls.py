from django.urls import path

from . import views

urlpatterns = [
    path("", views.ReportView.as_view(), name="report"),
    path("draft/", views.DraftView.as_view(), name="report-draft"),
    path("sign/", views.SignView.as_view(), name="report-sign"),
    path("amend/", views.AmendView.as_view(), name="report-amend"),
    path("versions/", views.VersionListView.as_view(), name="report-versions"),
]
