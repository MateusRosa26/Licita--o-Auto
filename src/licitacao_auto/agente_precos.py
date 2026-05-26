"""Price comparison agent with product specification matching."""

from __future__ import annotations

import json

from anthropic import AsyncAnthropic

from licitacao_auto.modelos import ExtracaoLicitacao, ResultadoBusca, AnaliseViabilidade

MODEL = "claude-sonnet-4-6"

ANALISE_TOOL = {
    "name": "registrar_analise",
    "description": "Registra a analise de viabilidade com validacao de especificacoes.",
    "input_schema": {
        "type": "object",
        "properties": {
            "itens": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_edital": {
                            "type": "string",
                            "description": "Nome do item conforme o edital",
                        },
                        "especificacoes_edital": {
                            "type": "string",
                            "description": "Especificacoes tecnicas exigidas no edital (marca, dimensoes, material, etc.)",
                        },
                        "produto_encontrado": {
                            "type": "string",
                            "description": "Nome do produto encontrado no mercado",
                        },
                        "especificacoes_produto": {
                            "type": "string",
                            "description": "Especificacoes do produto encontrado nos resultados de busca",
                        },
                        "match_confirmado": {
                            "type": "boolean",
                            "description": "true se o produto atende TODAS as especificacoes obrigatorias do edital",
                        },
                        "divergencias": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Lista de divergencias entre edital e produto encontrado (vazia se match perfeito)",
                        },
                        "preco_mercado_unitario": {
                            "type": "number",
                            "description": "Preco unitario do produto no mercado (R$), normalizado para a unidade do edital",
                        },
                        "fonte_preco": {
                            "type": "string",
                            "description": "Loja ou site de onde veio o preco",
                        },
                        "url_produto": {
                            "type": "string",
                            "description": "URL do produto encontrado",
                        },
                        "margem_unitaria_pct": {
                            "type": "number",
                            "description": "Margem bruta unitaria: (valor_edital - preco_mercado) / valor_edital * 100",
                        },
                        "confianca": {
                            "type": "string",
                            "enum": ["alta", "media", "baixa", "sem_match"],
                        },
                    },
                    "required": [
                        "item_edital", "especificacoes_edital", "produto_encontrado",
                        "especificacoes_produto", "match_confirmado", "divergencias",
                        "preco_mercado_unitario", "fonte_preco", "url_produto",
                        "margem_unitaria_pct", "confianca",
                    ],
                },
            },
            "valor_total_edital": {"type": "number"},
            "custo_total_mercado": {
                "type": "number",
                "description": "Soma (quantidade * preco_mercado_unitario) de todos os itens",
            },
            "margem_total_pct": {
                "type": "number",
                "description": "Margem bruta ponderada total em %",
            },
            "classificacao": {
                "type": "string",
                "enum": ["viavel", "marginal", "inviavel"],
            },
            "justificativa": {"type": "string"},
        },
        "required": [
            "itens", "valor_total_edital", "custo_total_mercado",
            "margem_total_pct", "classificacao", "justificativa",
        ],
    },
}

SYSTEM_PROMPT = """\
Voce eh um especialista em licitacoes brasileiras e comparacao de precos de produtos.

Sua tarefa eh analisar a viabilidade de uma licitacao comparando os itens do edital com \
produtos encontrados no mercado. O ponto CRITICO eh garantir que o produto encontrado \
REALMENTE atende as especificacoes do edital antes de considerar seu preco.

## Para cada item do edital:

### 1. EXTRAIR ESPECIFICACOES DO EDITAL
Identifique TODAS as especificacoes tecnicas exigidas na descricao do item:
- Marca/modelo (ou "qualquer marca" se nao especificado)
- Dimensoes (largura, altura, comprimento, volume, capacidade)
- Material, cor, acabamento
- Especificacoes tecnicas (voltagem, potencia, gramatura, velocidade, etc.)
- Certificacoes exigidas (INMETRO, ANVISA, etc.)
- Unidade de medida e forma de fornecimento (unidade, caixa, pacote, resma)

### 2. COMPARAR COM RESULTADOS DE BUSCA
Para cada resultado de busca, verifique se o produto atende TODAS as especificacoes \
obrigatorias do edital.

ATENCAO com armadilhas comuns:
- Preco de 1 unidade vs preco da caixa/pacote (normalize SEMPRE para a unidade do edital)
- Produto similar mas especificacao diferente (ex: papel A4 75g vs 90g)
- Mesmo nome mas capacidade diferente (ex: caneta 0.5mm vs 0.7mm)
- Voltagem errada (110V vs 220V vs bivolt)
- Marca diferente da exigida
- Modelo descontinuado ou versao anterior
- Embalagem diferente (ex: edital pede caixa com 50, resultado eh unidade avulsa)

### 3. CLASSIFICAR O MATCH
- match_confirmado=true SOMENTE se o produto atende todas as especificacoes obrigatorias
- match_confirmado=false se existe QUALQUER divergencia relevante (listar em divergencias)
- confianca "alta": especificacoes claras no edital E no resultado, match exato confirmado
- confianca "media": provavel match mas faltam detalhes para confirmar 100%
- confianca "baixa": match incerto, especificacoes vagas nos resultados
- confianca "sem_match": nenhum produto compativel encontrado nos resultados

### 4. EXTRAIR PRECO (priorize matches confirmados)
- Use o menor preco de fonte confiavel entre os matches confirmados
- Se nenhum match confirmado, use preco do produto mais proximo e marque confianca "baixa"
- Se nenhum resultado relevante, use preco_mercado_unitario=0 e confianca "sem_match"
- NORMALIZE para valor unitario na mesma unidade do edital

### 5. CALCULAR MARGEM
- Margem bruta = (valor_edital - preco_mercado) / valor_edital * 100
- Para a classificacao final, considere ~15% de custos adicionais (impostos, frete, operacional)
- Margem liquida estimada = margem bruta - 15 pontos percentuais

## Classificacao final (baseada na margem LIQUIDA ponderada total):
- "viavel": margem liquida >= 10%
- "marginal": margem liquida entre 3% e 10%
- "inviavel": margem liquida < 3%

Justifique em 2-3 frases, destacando itens criticos, nivel de confianca dos matches, \
e divergencias importantes encontradas."""


async def analisar_viabilidade(
    extracao: ExtracaoLicitacao,
    resultados_busca: list[ResultadoBusca],
    client: AsyncAnthropic | None = None,
) -> AnaliseViabilidade:
    """Analyze procurement viability with spec matching and price comparison."""
    if client is None:
        client = AsyncAnthropic()

    busca_por_termo = {r.termo: r.resultados for r in resultados_busca}

    itens_para_analise = []
    for item in extracao.itens:
        itens_para_analise.append({
            "item_edital": item.item_normalizado,
            "descricao_original": item.item_original,
            "valor_unitario_edital": item.valor_unitario_estimado,
            "valor_total_edital": item.valor_total_estimado,
            "quantidade": item.quantidade,
            "resultados_busca": busca_por_termo.get(item.termo_busca, []),
        })

    user_msg = json.dumps(
        {
            "valor_total_edital": extracao.valor_total_edital,
            "itens": itens_para_analise,
        },
        ensure_ascii=False,
    )

    response = await client.messages.create(
        model=MODEL,
        max_tokens=8192,
        system=SYSTEM_PROMPT,
        tools=[ANALISE_TOOL],
        tool_choice={"type": "tool", "name": "registrar_analise"},
        messages=[{"role": "user", "content": user_msg}],
    )

    tool_result = response.content[0].input
    return AnaliseViabilidade(**tool_result)
