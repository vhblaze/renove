from django.contrib import admin

from .models import ComboCliente, MovimentoCombo, Venda

admin.site.register(ComboCliente)
admin.site.register(MovimentoCombo)
admin.site.register(Venda)
