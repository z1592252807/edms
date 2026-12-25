from django.urls import path
from .views import live, ready
from . import mail_api

app_name = "system"
urlpatterns = [
    path("mail/configuration/",mail_api.configuration),
    path("mail/test/",mail_api.test_mail),
    path("mail/notifications/",mail_api.notifications),
    path("mail/notifications/<int:pk>/retry/",mail_api.retry),
    path("health/live/", live, name="live"),
    path("health/ready/", ready, name="ready"),
]
