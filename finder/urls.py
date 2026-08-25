from django.urls import path

from finder import views

urlpatterns = [
    path("", views.search, name="search"),
    path("api/pages/", views.autocomplete, name="autocomplete"),
]
