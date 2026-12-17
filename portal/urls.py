from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="portal-home"),
    path("login/", views.login, name="portal-login"),
    path("verify/", views.verify, name="portal-verify"),
    path("logout/", views.logout, name="portal-logout"),
    path("exams/<int:order_id>/", views.exam, name="portal-exam"),
]
