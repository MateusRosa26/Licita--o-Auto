# tests/test_extracao.py
import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

from licitacao_auto.extracao import extrair_itens
from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao


MOCK_CLAUDE_EXTRACTION = {
    "itens": [
        {
            "item_original": "Material caneta esferografica azul cx 50",
            "item_normalizado": "Caneta esferografica azul",
            "termo_busca": "caneta esferografica azul preco atacado caixa",
            "quantidade": 500,
            "valor_unitario_estimado": 2.50,
            "valor_total_estimado": 1250.00,
        }
    ],
    "valor_total_edital": 25000.00,
    "resumo": "Aquisicao de material de escritorio",
    "categoria": "Material de Escritorio",
}


def _make_licitacao(**kwargs) -> Licitacao:
    defaults = dict(
        numero="PE 001/2026",
        orgao="Prefeitura X",
        valor_estimado=25000.00,
        data_pregao=datetime(2026, 5, 1),
        link="https://pncp.gov.br/12345",
        estado="SP",
        cidade="Campinas",
        objeto="Aquisicao de material de escritorio",
        itens_raw=[
            {"descricao": "caneta esferografica azul cx 50", "quantidade": 500, "valorUnitarioEstimado": 2.50}
        ],
    )
    defaults.update(kwargs)
    return Licitacao(**defaults)


@pytest.mark.asyncio
async def test_extrair_itens_returns_extracao():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_EXTRACTION
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    lic = _make_licitacao()
    result = await extrair_itens(lic, client=mock_client)

    assert isinstance(result, ExtracaoLicitacao)
    assert len(result.itens) == 1
    assert result.itens[0].item_normalizado == "Caneta esferografica azul"
    assert result.categoria == "Material de Escritorio"


@pytest.mark.asyncio
async def test_extrair_itens_calls_claude_with_correct_model():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_EXTRACTION
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    lic = _make_licitacao()
    await extrair_itens(lic, client=mock_client)

    call_kwargs = mock_client.messages.create.call_args.kwargs
    assert call_kwargs["model"] == "claude-haiku-4-5-20251001"
