"""PNCP API client — fetches and filters Brazilian government procurements."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, time

import httpx

from licitacao_auto.modelos import Licitacao

PNCP_BASE = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds


def _gerar_link_pncp(numero_controle: str) -> str:
    """Generate PNCP portal link from control number."""
    if not numero_controle:
        return ""
    return f"https://pncp.gov.br/app/editais/{numero_controle}"


def _parse_licitacao(raw: dict) -> Licitacao:
    """Parse a single PNCP API result into a Licitacao model."""
    orgao = raw.get("orgaoEntidade", {})
    unidade = raw.get("unidadeOrgao", {})
    dt_str = raw.get("dataEncerramentoProposta") or ""
    dt = datetime.fromisoformat(dt_str) if dt_str else datetime.now()

    complementar = (raw.get("informacaoComplementar") or "").lower()
    me_mei = any(kw in complementar for kw in ["me/epp", "me/mei", "exclusivo me", "microempresa"])

    return Licitacao(
        numero=raw.get("numeroCompra") or "",
        orgao=orgao.get("razaoSocial") or "",
        valor_estimado=raw.get("valorTotalEstimado") or 0.0,
        data_pregao=dt,
        hora_pregao=time(dt.hour, dt.minute) if dt_str else None,
        link=_gerar_link_pncp(raw.get("numeroControlePNCP") or ""),
        estado=unidade.get("ufSigla") or orgao.get("uf") or "",
        cidade=unidade.get("municipioNome") or orgao.get("municipio") or "",
        preferencial_me_mei=me_mei,
        objeto=raw.get("objetoCompra") or "",
        itens_raw=[],
        numero_controle_pncp=raw.get("numeroControlePNCP") or "",
        cnpj=orgao.get("cnpj") or "",
        ano_compra=raw.get("anoCompra") or 0,
        sequencial_compra=raw.get("sequencialCompra") or 0,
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

    async with httpx.AsyncClient(timeout=60) as client:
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
    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            response = await client.get(url, params=params)
            if response.status_code == 200:
                return response
            last_error = f"status {response.status_code}"
        except httpx.TimeoutException:
            last_error = "timeout"
        if attempt < MAX_RETRIES - 1:
            await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))

    raise Exception(f"PNCP API falhou apos {MAX_RETRIES} tentativas ({last_error})")


PNCP_ITENS_BASE = "https://pncp.gov.br/api/pncp/v1/orgaos"


PNCP_DETALHE_BASE = "https://pncp.gov.br/api/consulta/v1/orgaos"


async def buscar_link_edital(
    licitacao: Licitacao,
    client: httpx.AsyncClient,
) -> str:
    """Fetch the real edital link from PNCP detail API with retry."""
    if not licitacao.cnpj or not licitacao.ano_compra or not licitacao.sequencial_compra:
        return ""
    url = f"{PNCP_DETALHE_BASE}/{licitacao.cnpj}/compras/{licitacao.ano_compra}/{licitacao.sequencial_compra}"
    for attempt in range(MAX_RETRIES):
        try:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                return data.get("linkSistemaOrigem") or ""
            if resp.status_code >= 500 and attempt < MAX_RETRIES - 1:
                await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))
                continue
            return ""
        except Exception:
            if attempt < MAX_RETRIES - 1:
                await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))
                continue
            return ""
    return ""


async def buscar_itens_licitacao(
    licitacao: Licitacao,
    client: httpx.AsyncClient | None = None,
) -> list[dict]:
    """Fetch items for a specific procurement from PNCP (all pages)."""
    if not licitacao.cnpj or not licitacao.ano_compra or not licitacao.sequencial_compra:
        return []

    url = f"{PNCP_ITENS_BASE}/{licitacao.cnpj}/compras/{licitacao.ano_compra}/{licitacao.sequencial_compra}/itens"
    should_close = client is None
    if client is None:
        client = httpx.AsyncClient(timeout=60)

    all_items: list[dict] = []
    pagina = 1
    try:
        while True:
            resp = await client.get(url, params={"pagina": pagina, "tamanhoPagina": 500})
            if resp.status_code != 200:
                break
            page_items = resp.json()
            if not isinstance(page_items, list) or not page_items:
                break
            for it in page_items:
                all_items.append({
                    "descricao": it.get("descricao", ""),
                    "quantidade": it.get("quantidade", 0),
                    "valorUnitarioEstimado": it.get("valorUnitarioEstimado", 0),
                    "valorTotal": it.get("valorTotal", 0),
                    "unidadeMedida": it.get("unidadeMedida", ""),
                    "materialOuServico": it.get("materialOuServico", ""),
                })
            if len(page_items) < 500:
                break
            pagina += 1
        return all_items
    except Exception:
        return all_items
    finally:
        if should_close:
            await client.aclose()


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


def eh_licitacao_material(licitacao: Licitacao) -> bool:
    """Return True if procurement has at least one material item (not service-only)."""
    if not licitacao.itens_raw:
        return True
    materiais = sum(
        1 for it in licitacao.itens_raw
        if it.get("materialOuServico", "").upper() == "M"
    )
    return materiais > 0
