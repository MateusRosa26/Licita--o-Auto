import pytest
from unittest.mock import AsyncMock, MagicMock

from licitacao_auto.avaliacao import avaliar_margem
from licitacao_auto.modelos import ExtracaoLicitacao, ItemExtraido, ResultadoBusca, AvaliacaoLicitacao


MOCK_CLAUDE_AVALIACAO = {
    "itens": [
        {
            "item": "Caneta esferografica azul",
            "valor_edital_unitario": 2.50,
            "preco_mercado_estimado": 1.20,
            "fonte_preco": "Mercado Livre - Caixa 50un por R$60",
            "margem_unitaria_pct": 52.0,
            "confianca_preco": "alta",
        }
    ],
    "valor_total_edital": 25000.00,
    "custo_total_estimado": 14000.00,
    "margem_total_pct": 44.0,
    "classificacao": "viavel",
    "justificativa": "Margem ponderada de 44%. Todos os itens com margem positiva.",
}


def _make_extracao() -> ExtracaoLicitacao:
    return ExtracaoLicitacao(
        itens=[
            ItemExtraido(
                item_original="caneta azul cx 50",
                item_normalizado="Caneta esferografica azul",
                termo_busca="caneta esferografica azul preco atacado",
                quantidade=500,
                valor_unitario_estimado=2.50,
                valor_total_estimado=1250.00,
            )
        ],
        valor_total_edital=25000.00,
        resumo="Material de escritorio",
        categoria="Material de Escritorio",
    )


def _make_resultados_busca() -> list[ResultadoBusca]:
    return [
        ResultadoBusca(
            termo="caneta esferografica azul preco atacado",
            resultados=[
                {"titulo": "Caneta BIC Caixa 50", "snippet": "R$ 59,90", "url": "https://ml.com/123"},
            ],
        )
    ]


@pytest.mark.asyncio
async def test_avaliar_margem_retorna_avaliacao():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_AVALIACAO
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    extracao = _make_extracao()
    busca = _make_resultados_busca()

    result = await avaliar_margem(extracao, busca, client=mock_client)

    assert isinstance(result, AvaliacaoLicitacao)
    assert result.classificacao == "viavel"
    assert result.margem_total_pct == 44.0
    assert len(result.itens) == 1


@pytest.mark.asyncio
async def test_avaliar_margem_usa_haiku():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_AVALIACAO
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    await avaliar_margem(_make_extracao(), _make_resultados_busca(), client=mock_client)

    call_kwargs = mock_client.messages.create.call_args.kwargs
    assert call_kwargs["model"] == "claude-haiku-4-5-20251001"
