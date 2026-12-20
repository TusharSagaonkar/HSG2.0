from django.urls import path

from . import views

app_name = "vendors"
urlpatterns = [
    path("gst/captcha/", views.gst_captcha, name="gst-captcha"),
    path("gst/verify/", views.gst_verify, name="gst-verify"),
    path("", views.vendor_list, name="list"),
    path("add/", views.vendor_form, name="add"),
    path("<int:pk>/edit/", views.vendor_form, name="edit"),
]
