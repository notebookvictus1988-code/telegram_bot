from django.urls import path
from . import views

urlpatterns = [
    path("login/", views.OperatorLoginView.as_view(), name="login"),
    path("logout/", views.OperatorLogoutView.as_view(), name="logout"),
    path("", views.application_list_view, name="application_list"),
    path("applications/<int:app_id>/", views.application_detail_view, name="application_detail"),
    path("mini-app/", views.mini_app_view, name="mini_app"),
    path("api/applications/<int:app_id>/sign/", views.sign_application_api, name="sign_application"),
    path("mini-app/app.js", views.mini_app_js, name="mini_app_js"),
    path("mini-app/styles.css", views.mini_app_css, name="mini_app_css"),
]