from django.contrib import admin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("email", "nome", "is_staff", "is_active", "deve_trocar_senha")
    exclude = ("password", "codigo_recuperacao_hash")
    readonly_fields = ("last_login",)
