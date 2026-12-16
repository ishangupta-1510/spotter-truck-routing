from django.urls import include, path, re_path

from trips.views import spa_index

urlpatterns = [
    path("api/", include("trips.urls")),
    re_path(r"^(?!api/|static/).*$", spa_index),
]
