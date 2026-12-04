from django.urls import path

from project.web.views import route_planner


urlpatterns = [
    path("", route_planner, name="route_planner"),
]
