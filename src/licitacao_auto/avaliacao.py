"""Claude-powered margin evaluation."""

from __future__ import annotations

import json

from anthropic import AsyncAnthropic

from licitacao_auto.modelos import ExtracaoLicitacao, ResultadoBusca, AvaliacaoLicitacao

MODEL = "claude-haiku-4-5-20251001"

EVALUATION_TOOL = {
    "name": "registrar_avaliacao",
    "description": "Registra a avaliacao de margem de lucro de uma licitacao.",
    "input_schema": {
        "type": "object",
        "properties": {
            "itens": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "item": {"type": "string"},
                        "valor_edital_unitario": {"type": "number"},
                        "preco_mercado_estimado": {"type": "number"},
                        "fonte_preco": {"type": "string"},
                        "margem_unitaria_pct": {"type": "number"},
                        "confianca_preco": {
                            "type": "string",
                            "enum": ["alta", "media", "baixa", "sem_dados"],
                        },
                    },
                    "required": [
                        "item", "valor_edital_unitario", "preco_mercado_estimado",
                        "fonte_preco", "margem_unitaria_pct", "confianca_preco",
                    ],
                },
            },
            "valor_total_edital": {"type": "number"},
            "custo_total_estimado": {"type": "number"},
            "margem_total_pct": {"type": "number"},
            "classificacao": {"type": "string", "enum": ["viavel", "marginal", "inviavel"]},
            "justificativa": {"type": "string"},
        },
        "required": [
            "itens", "valor_total_edital", "custo_total_estimado",
            "margem_total_pct", "classificacao", "justificativa",
        ],
    },
}

SYSTEM_PROMPT = """Voce eh um analista de viabilidade de licitacoes brasileiras.

Receba os itens extraidos de uma licitacao e os resultados de pesquisa de precos de mercado.

Para cada item:
- Interprete os precos encontrados nos resultados de busca
- Normalize para valor unitario (ex: "Caixa 50un por R$60" = R$1,20/un)
- Calcule a margem: (valor_edital - preco_mercado) / valor_edital * 100
- Avalie a confianca do preco encontrado (alta/media/baixa/sem_dados)

Calcule a margem ponderada TOTAL (considerando quantidade x valor de cada item).
A margem total eh o que importa, nao a margem individual.

Classificacao:
- "viavel": margem total >= 10%
- "marginal": margem total entre 5% e 10%
- "inviavel": margem total < 5%

Justifique a classificacao em 1-2 frases."""


async def avaliar_margem(
    extracao: ExtracaoLicitacao,
    resultados_busca: list[ResultadoBusca],
    client: AsyncAnthropic | None = None,
) -> AvaliacaoLicitacao:
    if client is None:
        client = AsyncAnthropic()

    busca_por_termo = {r.termo: r.resultados for r in resultados_busca}

    itens_com_busca = []
    for item in extracao.itens:
        itens_com_busca.append({
            "item": item.item_normalizado,
            "valor_unitario_edital": item.valor_unitario_estimado,
            "valor_total_edital": item.valor_total_estimado,
            "quantidade": item.quantidade,
            "resultados_busca": busca_por_termo.get(item.termo_busca, []),
        })

    user_msg = json.dumps(
        {
            "valor_total_edital": extracao.valor_total_edital,
            "itens": itens_com_busca,
        },
        ensure_ascii=False,
    )

    response = await client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[EVALUATION_TOOL],
        tool_choice={"type": "tool", "name": "registrar_avaliacao"},
        messages=[{"role": "user", "content": user_msg}],
    )

    tool_result = response.content[0].input
    return AvaliacaoLicitacao(**tool_result)
