"""Formatos JSON de combos e vendas (visão da Ana). Dinheiro em centavos; a tela formata."""

from core import relogio


def movimento_para_dict(m) -> dict:
    return {
        "id": str(m.id),
        "tipo": m.tipo,
        "motivo": m.motivo,
        "observacao": m.observacao,
        "agendamento_codigo": m.agendamento.codigo if m.agendamento_id else None,
        "ocorrido_em": m.ocorrido_em.astimezone(relogio.fuso()).isoformat(),
    }


def venda_para_dict(v) -> dict:
    return {
        "id": str(v.id),
        "cliente": {"id": str(v.cliente_id), "nome": v.cliente.nome},
        "tipo": v.tipo,
        "descricao": v.descricao,
        "combo_id": str(v.combo_id) if v.combo_id else None,
        "agendamento_id": str(v.agendamento_id) if v.agendamento_id else None,
        "valor_tabela_centavos": v.valor_tabela_centavos,
        "valor_cobrado_centavos": v.valor_cobrado_centavos,
        "motivo_desconto": v.motivo_desconto,
        "forma_pagamento": v.forma_pagamento,
        "vendida_em": v.vendida_em.isoformat(),
        "estornada": v.estornada_em is not None,
        "motivo_estorno": v.motivo_estorno,
    }
