"""PNCP API client — fetches and filters Brazilian government procurements."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, time

import httpx

from licitacao_auto.modelos import Licitacao

PNCP_BASE = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds


def _parse_licitacao(raw: dict) -> Licitacao:
    """Parse a single PNCP API result into a Licitacao model."""
    orgao = raw.get("orgaoEntidade", {})
    dt_str = raw.get("dataEncerramentoProposta", "")
    dt = datetime.fromisoformat(dt_str) if dt_str else datetime.now()

    complementar = (raw.get("informacaoComplementar") or "").lower()
    me_mei = any(kw in complementar for kw in ["me/epp", "me/mei", "exclusivo me", "microempresa"])

    return Licitacao(
        numero=raw.get("numeroCompra", ""),
        orgao=orgao.get("razaoSocial", ""),
        valor_estimado=raw.get("valorTotalEstimado", 0.0),
        data_pregao=dt,
        hora_pregao=time(dt.hour, dt.minute) if dt_str else None,
        link=raw.get("linkSistemaOrigem", ""),
        estado=orgao.get("uf", ""),
        cidade=orgao.get("municipio", ""),
        preferencial_me_mei=me_mei,
        objeto=raw.get("objetoCompra", ""),
        itens_raw=[],
    )


async def buscar_licitacoes(
    dias_busca: int = 2,
    pagina_tamanho: int = 50,
) -> list[Licitacao]:
    """Fetch procurements from PNCP API with retry logic."""
    hoje = datetime.now()
    data_inicial = (hoje - timedelta(days=dias_busca)).strftime("%Y%m%d")
    data_final = hoje.strftime("%Y%m%d")

    licitacoes: list[Licitacao] = []
    pagina = 1

    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            params = {
                "dataInicial": data_inicial,
                "dataFinal": data_final,
                "codigoModalidadeContratacao": 6,
                "pagina": pagina,
                "tamanhoPagina": pagina_tamanho,
            }

            response = await _request_with_retry(client, PNCP_BASE, params)
            data = response.json()

            for item in data.get("data", []):
                licitacoes.append(_parse_licitacao(item))

            total_paginas = data.get("totalPaginas", 1)
            if pagina >= total_paginas:
                break
            pagina += 1

    return licitacoes


async def _request_with_retry(
    client: httpx.AsyncClient,
    url: str,
    params: dict,
) -> httpx.Response:
    """HTTP GET with exponential backoff retry."""
    for attempt in range(MAX_RETRIES):
        response = await client.get(url, params=params)
        if response.status_code == 200:
            return response
        if attempt < MAX_RETRIES - 1:
            await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))

    raise Exception(f"PNCP API falhou apos {MAX_RETRIES} tentativas (status {response.status_code})")


def filtrar_licitacoes(
    licitacoes: list[Licitacao],
    valor_min: float = 0,
    valor_max: float = float("inf"),
    itens_min: int = 1,
    dias_min_pregao: int = 0,
    uf: str | None = None,
) -> list[Licitacao]:
    """Apply client-side filters to procurement list."""
    hoje = datetime.now()
    resultado = []

    for lic in licitacoes:
        if lic.valor_estimado < valor_min or lic.valor_estimado > valor_max:
            continue
        dias_ate_pregao = (lic.data_pregao - hoje).days
        if dias_ate_pregao < dias_min_pregao:
            continue
        if uf and lic.estado.upper() != uf.upper():
            continue
        resultado.append(lic)

    return resultado
