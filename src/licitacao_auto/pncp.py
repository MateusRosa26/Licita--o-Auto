"""PNCP API client — uses Playwright browser to bypass WAF protection."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, time

from licitacao_auto.modelos import Licitacao

PNCP_SEARCH = "/api/consulta/v1/contratacoes/publicacao"
PNCP_ITENS = "/api/pncp/v1/orgaos"
MAX_RETRIES = 3
BACKOFF_BASE = 2
MODALIDADES = [6, 8, 4]  # Pregao Eletronico, Dispensa, Concorrencia


class PNCPClient:
    """Browser-based PNCP API client that passes WAF/JS challenge."""

    def __init__(self):
        self._playwright = None
        self._browser = None
        self._page = None

    async def __aenter__(self):
        from playwright.async_api import async_playwright
        self._playwright = await async_playwright().start()
        # Try connecting to existing Chrome via CDP (best WAF bypass)
        try:
            self._browser = await self._playwright.chromium.connect_over_cdp(
                "http://localhost:9222", timeout=5000,
            )
        except Exception:
            # Fallback: launch with system Chrome + stealth flags
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-first-run",
                "--no-default-browser-check",
            ]
            try:
                self._browser = await self._playwright.chromium.launch(
                    channel="chrome", headless=True, args=launch_args,
                )
            except Exception:
                self._browser = await self._playwright.chromium.launch(
                    headless=True, args=launch_args,
                )
        ctx = self._browser.contexts[0] if self._browser.contexts else await self._browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="pt-BR",
        )
        self._page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await self._page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        await self._page.goto(
            "https://pncp.gov.br/app/editais?q=&status=recebendo_proposta&pagina=1",
            wait_until="networkidle",
            timeout=30000,
        )
        return self

    async def __aexit__(self, *args):
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def fetch_json(self, path: str):
        for attempt in range(MAX_RETRIES):
            try:
                result = await self._page.evaluate(
                    """async (url) => {
                        try {
                            const r = await fetch(url, {headers: {'Accept': 'application/json'}});
                            if (!r.ok) return {_err: r.status};
                            return await r.json();
                        } catch(e) { return {_err: -1}; }
                    }""",
                    path,
                )
                if isinstance(result, dict) and "_err" in result:
                    if result["_err"] >= 500 and attempt < MAX_RETRIES - 1:
                        await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))
                        continue
                    return None
                return result
            except Exception:
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))
                    continue
                return None
        return None

    async def fetch_batch(self, paths: list[str | None], chunk_size: int = 10) -> list:
        all_results: list = []
        for i in range(0, len(paths), chunk_size):
            chunk = paths[i : i + chunk_size]
            results = await self._page.evaluate(
                """async (urls) => {
                    return Promise.all(urls.map(async url => {
                        if (!url) return null;
                        try {
                            const r = await fetch(url, {headers: {'Accept': 'application/json'}});
                            if (!r.ok) return null;
                            return await r.json();
                        } catch { return null; }
                    }));
                }""",
                chunk,
            )
            all_results.extend(results)
        return all_results


def _gerar_link_pncp(numero_controle: str) -> str:
    if not numero_controle:
        return ""
    return f"https://pncp.gov.br/app/editais/{numero_controle}"


def _parse_licitacao(raw: dict) -> Licitacao:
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
        srp=raw.get("srp") in (True, 1),
        objeto=raw.get("objetoCompra") or "",
        itens_raw=[],
        numero_controle_pncp=raw.get("numeroControlePNCP") or "",
        cnpj=orgao.get("cnpj") or "",
        ano_compra=raw.get("anoCompra") or 0,
        sequencial_compra=raw.get("sequencialCompra") or 0,
        link_sistema_origem=raw.get("linkSistemaOrigem") or "",
    )


def _parse_item(it: dict) -> dict:
    return {
        "descricao": it.get("descricao", ""),
        "quantidade": it.get("quantidade", 0),
        "valorUnitarioEstimado": it.get("valorUnitarioEstimado", 0),
        "valorTotal": it.get("valorTotal", 0),
        "unidadeMedida": it.get("unidadeMedida", ""),
        "materialOuServico": it.get("materialOuServico", ""),
    }


async def buscar_licitacoes(
    pncp: PNCPClient,
    dias_busca: int = 2,
    pagina_tamanho: int = 500,
    modalidades: list[int] | None = None,
) -> list[Licitacao]:
    hoje = datetime.now()
    data_inicial = (hoje - timedelta(days=dias_busca)).strftime("%Y%m%d")
    data_final = hoje.strftime("%Y%m%d")

    licitacoes: list[Licitacao] = []
    seen: set[str] = set()

    for modalidade in (modalidades or MODALIDADES):
        pagina = 1
        while True:
            path = (
                f"{PNCP_SEARCH}?dataInicial={data_inicial}&dataFinal={data_final}"
                f"&codigoModalidadeContratacao={modalidade}&pagina={pagina}"
                f"&tamanhoPagina={pagina_tamanho}"
            )
            data = await pncp.fetch_json(path)
            if data is None:
                break

            for item in data.get("data", []):
                ctrl = item.get("numeroControlePNCP", "")
                if ctrl and ctrl in seen:
                    continue
                if ctrl:
                    seen.add(ctrl)
                licitacoes.append(_parse_licitacao(item))

            total_paginas = data.get("totalPaginas", 1)
            if pagina >= total_paginas:
                break
            pagina += 1

    return licitacoes


async def buscar_itens_batch(
    licitacoes: list[Licitacao],
    pncp: PNCPClient,
) -> None:
    paths: list[str | None] = []
    for lic in licitacoes:
        if lic.cnpj and lic.ano_compra and lic.sequencial_compra:
            paths.append(
                f"{PNCP_ITENS}/{lic.cnpj}/compras"
                f"/{lic.ano_compra}/{lic.sequencial_compra}"
                f"/itens?pagina=1&tamanhoPagina=500"
            )
        else:
            paths.append(None)

    results = await pncp.fetch_batch(paths)

    for lic, raw_items in zip(licitacoes, results):
        if isinstance(raw_items, list):
            lic.itens_raw = [_parse_item(it) for it in raw_items]
        else:
            lic.itens_raw = []


def filtrar_licitacoes(
    licitacoes: list[Licitacao],
    valor_min: float = 0,
    valor_max: float = float("inf"),
    dias_min_pregao: int = 0,
    uf: str | None = None,
    excluir_srp: bool = True,
) -> list[Licitacao]:
    hoje = datetime.now()
    resultado = []

    for lic in licitacoes:
        if excluir_srp and lic.srp:
            continue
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
    if not licitacao.itens_raw:
        return True
    return any(
        it.get("materialOuServico", "").upper() == "M"
        for it in licitacao.itens_raw
    )
