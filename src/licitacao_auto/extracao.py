"""Claude-powered item extraction and normalization."""

from __future__ import annotations

import json

from anthropic import AsyncAnthropic

from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao

MODEL = "claude-haiku-4-5-20251001"

EXTRACTION_TOOL = {
    "name": "registrar_extracao",
    "description": "Registra os itens extraidos e normalizados de uma licitacao.",
    "input_schema": {
        "type": "object",
        "properties": {
            "itens": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_original": {"type": "string"},
                        "item_normalizado": {"type": "string"},
                        "termo_busca": {"type": "string"},
                        "quantidade": {"type": "integer"},
                        "valor_unitario_estimado": {"type": "number"},
                        "valor_total_estimado": {"type": "number"},
                    },
                    "required": [
                        "item_original", "item_normalizado", "termo_busca",
                        "quantidade", "valor_unitario_estimado", "valor_total_estimado",
                    ],
                },
            },
            "valor_total_edital": {"type": "number"},
            "resumo": {"type": "string"},
            "categoria": {"type": "string"},
        },
        "required": ["itens", "valor_total_edital", "resumo", "categoria"],
    },
}

SYSTEM_PROMPT = """Voce eh um especialista em licitacoes brasileiras.
Receba os dados de uma licitacao e extraia os itens.

Para cada item:
- Normalize o nome (remova codigos, abreviacoes desnecessarias)
- Gere um termo de busca otimizado para encontrar o preco em lojas brasileiras online.
  O termo deve ser descritivo e incluir especificacoes relevantes para encontrar o produto exato:
  * Inclua marca e modelo se especificados no edital
  * Inclua dimensoes, capacidade ou gramatura quando relevante
  * Inclua "comprar" no termo para priorizar paginas de produto
  * NAO inclua nomes de lojas especificas (a busca ja filtra por sites .com.br)
  * Exemplo bom: "papel sulfite a4 75g resma 500 folhas comprar"
  * Exemplo bom: "nobreak senoidal 1400va bivolt comprar"
  * Exemplo ruim: "papel a4 kalunga preco" (muito generico, loja especifica)
- Normalize unidades (ex: "Caixa 50un por R$60" deve virar valor unitario R$1,20)
- Mantenha quantidades e valores estimados

Classifique a categoria geral dos produtos (ex: Material de Escritorio, Eletronicos, Informatica, etc.)
Gere um resumo curto do objeto da licitacao."""


async def extrair_itens(
    licitacao: Licitacao,
    client: AsyncAnthropic | None = None,
) -> ExtracaoLicitacao:
    """Extract and normalize items from a procurement using Claude."""
    if client is None:
        client = AsyncAnthropic()

    user_msg = json.dumps(
        {
            "objeto": licitacao.objeto,
            "valor_estimado": licitacao.valor_estimado,
            "itens": licitacao.itens_raw,
        },
        ensure_ascii=False,
    )

    response = await client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[EXTRACTION_TOOL],
        tool_choice={"type": "tool", "name": "registrar_extracao"},
        messages=[{"role": "user", "content": user_msg}],
    )

    tool_result = response.content[0].input
    return ExtracaoLicitacao(**tool_result)
