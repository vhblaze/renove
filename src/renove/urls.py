from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # --- API --- (cada frente adiciona o seu include aqui)
    path("api/", include("core.urls")),
    path("api/auth/", include("contas.urls")),
    path("api/", include("catalogo.urls")),
    path("api/", include("configuracao.urls")),
    # --- Páginas ---
    path("", include("core.urls_paginas")),
    path("", include("contas.urls_paginas")),
    path("", include("configuracao.urls_paginas")),
]
