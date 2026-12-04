from django.urls import path

from project.web.views import home, route_planner, taraz_map


urlpatterns = [
    path("", home, name="home"),
    path("walk/", route_planner, name="route_planner"),
    path("taraz/", taraz_map, name="taraz_map"),
]
