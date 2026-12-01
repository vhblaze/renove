from django.conf import settings
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # --- API --- (cada frente adiciona o seu include aqui)
    path("api/", include("core.urls")),
    path("api/auth/", include("contas.urls")),
    path("api/", include("catalogo.urls")),
    path("api/", include("configuracao.urls")),
    path("api/", include("agenda.urls")),
    path("api/", include("painel.urls")),
    path("api/", include("publico.urls")),
    path("api/", include("clientes.urls")),
    path("api/", include("combos.urls")),
    path("api/", include("gestao.urls")),
    # --- Páginas ---
    path("", include("core.urls_paginas")),
    path("", include("contas.urls_paginas")),
    path("", include("configuracao.urls_paginas")),
    path("", include("painel.urls_paginas")),
    path("", include("publico.urls_paginas")),
    path("", include("gestao.urls_paginas")),
]

# Login próprio do admin burla o bloqueio por tentativas: só em dev (veja settings.ADMIN_HABILITADO).
if settings.ADMIN_HABILITADO:
    urlpatterns.insert(0, path("admin/", admin.site.urls))
