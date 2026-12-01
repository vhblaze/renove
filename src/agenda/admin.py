from django.contrib import admin

from .models import Agendamento, Bloqueio, EventoAgendamento

admin.site.register(Agendamento)
admin.site.register(EventoAgendamento)
admin.site.register(Bloqueio)
