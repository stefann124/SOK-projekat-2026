from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("load", views.load, name="load"),
    path("clear", views.clear, name="clear"),
    path("visualizer", views.choose_visualizer, name="visualizer"),
    path("layout", views.layout, name="layout"),
]
