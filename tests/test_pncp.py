import httpx
import respx
import pytest
from datetime import datetime, timedelta

from licitacao_auto.pncp import buscar_licitacoes, filtrar_licitacoes, _parse_licitacao
from licitacao_auto.modelos import Licitacao


PNCP_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"


def test_parse_licitacao_from_api_response(sample_pncp_response):
    raw = sample_pncp_response["data"][0]
    lic = _parse_licitacao(raw)

    assert isinstance(lic, Licitacao)
    assert lic.orgao == "Prefeitura Municipal de Campinas"
    assert lic.estado == "SP"
    assert lic.valor_estimado == 25000.00
    assert lic.preferencial_me_mei is True


def test_parse_licitacao_no_me_mei(sample_pncp_response):
    raw = sample_pncp_response["data"][1]
    lic = _parse_licitacao(raw)
    assert lic.preferencial_me_mei is False


@respx.mock
@pytest.mark.asyncio
async def test_buscar_licitacoes_paginacao(sample_pncp_response):
    respx.get(PNCP_URL).mock(
        return_value=httpx.Response(200, json=sample_pncp_response)
    )

    resultado = await buscar_licitacoes(dias_busca=2)
    assert len(resultado) == 2
    assert resultado[0].orgao == "Prefeitura Municipal de Campinas"


@respx.mock
@pytest.mark.asyncio
async def test_buscar_licitacoes_retry_on_error(sample_pncp_response):
    route = respx.get(PNCP_URL)
    route.side_effect = [
        httpx.Response(500),
        httpx.Response(200, json=sample_pncp_response),
    ]

    resultado = await buscar_licitacoes(dias_busca=2)
    assert len(resultado) == 2


@respx.mock
@pytest.mark.asyncio
async def test_buscar_licitacoes_all_retries_fail():
    respx.get(PNCP_URL).mock(return_value=httpx.Response(500))

    with pytest.raises(Exception, match="PNCP"):
        await buscar_licitacoes(dias_busca=2)


def test_filtrar_por_valor():
    lics = [
        Licitacao(
            numero="1", orgao="A", valor_estimado=5000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao de material",
        ),
        Licitacao(
            numero="2", orgao="B", valor_estimado=15000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao de material",
        ),
        Licitacao(
            numero="3", orgao="C", valor_estimado=50000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao de material",
        ),
    ]
    result = filtrar_licitacoes(lics, valor_min=10000, valor_max=40000)
    assert len(result) == 1
    assert result[0].numero == "2"


def test_filtrar_por_dias_min_pregao():
    hoje = datetime.now()
    lics = [
        Licitacao(
            numero="1", orgao="A", valor_estimado=15000,
            data_pregao=hoje + timedelta(days=5),
            link="", estado="SP", cidade="SP", objeto="Aquisicao",
        ),
        Licitacao(
            numero="2", orgao="B", valor_estimado=15000,
            data_pregao=hoje + timedelta(days=15),
            link="", estado="SP", cidade="SP", objeto="Aquisicao",
        ),
    ]
    result = filtrar_licitacoes(lics, dias_min_pregao=10)
    assert len(result) == 1
    assert result[0].numero == "2"


def test_filtrar_por_uf():
    lics = [
        Licitacao(
            numero="1", orgao="A", valor_estimado=15000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao",
        ),
        Licitacao(
            numero="2", orgao="B", valor_estimado=15000, data_pregao=datetime(2026, 5, 1),
            link="", estado="RJ", cidade="RJ", objeto="Aquisicao",
        ),
    ]
    result = filtrar_licitacoes(lics, uf="SP")
    assert len(result) == 1
    assert result[0].estado == "SP"
