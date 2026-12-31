from django.urls import path

from . import views

urlpatterns = [
    path("code/", views.CodeView.as_view()),
    path("register/", views.RegisterView.as_view()),
    path("reset/", views.ResetView.as_view()),
    path("login/", views.LoginView.as_view()),
    path("logout/", views.LogoutView.as_view()),
    path("password/", views.PasswordView.as_view()),
    path("me/", views.MeView.as_view()),
    path("providers/", views.ProvidersView.as_view()),
    path("google/start/", views.GoogleStartView.as_view()),
    path("google/callback/", views.GoogleCallbackView.as_view()),
]
