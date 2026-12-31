from django.urls import path

from . import views

urlpatterns = [
    path("", views.ChatsView.as_view()),
    path("<int:pk>/messages/", views.MessagesView.as_view()),
    path("<int:pk>/read/", views.ReadView.as_view()),
]
