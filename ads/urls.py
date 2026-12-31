from django.urls import path

from . import views

urlpatterns = [
    path("", views.AdsView.as_view()),
    path("mine/", views.MineView.as_view()),
    path("counts/", views.CountsView.as_view()),
    path("<int:pk>/", views.AdView.as_view()),
    path("<int:pk>/phone/", views.PhoneView.as_view()),
    path("<int:pk>/view/", views.ViewView.as_view()),
    path("<int:pk>/report/", views.ReportView.as_view()),
]
