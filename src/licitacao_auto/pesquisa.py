"""Brave Search API client for market price lookup."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import date
from pathlib import Path

import httpx

from licitacao_auto.modelos import ResultadoBusca

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
DEFAULT_CACHE_DIR = Path("cache")


def _cache_path(termo: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> Path:
    hoje = date.today().isoformat()
    term_hash = hashlib.md5(termo.encode()).hexdigest()[:12]
    return cache_dir / f"{hoje}_{term_hash}.json"


def _save_cache(resultado: ResultadoBusca, cache_dir: Path = DEFAULT_CACHE_DIR) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(resultado.termo, cache_dir)
    path.write_text(resultado.model_dump_json(), encoding="utf-8")


def _load_cache(termo: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> ResultadoBusca | None:
    path = _cache_path(termo, cache_dir)
    if path.exists():
        return ResultadoBusca.model_validate_json(path.read_text(encoding="utf-8"))
    return None


async def buscar_preco(
    termo: str,
    api_key: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> ResultadoBusca:
    cached = _load_cache(termo, cache_dir)
    if cached:
        return cached

    query = f"{termo} site:com.br"

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            BRAVE_URL,
            params={
                "q": query,
                "count": 10,
                "country": "BR",
                "search_lang": "pt-br",
                "extra_snippets": True,
            },
            headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
        )
        response.raise_for_status()

    data = response.json()
    raw_results = data.get("web", {}).get("results", [])

    parsed = []
    for r in raw_results:
        snippets = [r.get("description", "")]
        for extra in r.get("extra_snippets", []):
            snippets.append(extra)
        parsed.append({
            "titulo": r.get("title", ""),
            "snippet": " | ".join(s for s in snippets if s),
            "url": r.get("url", ""),
        })

    resultado = ResultadoBusca(termo=termo, resultados=parsed)

    _save_cache(resultado, cache_dir)
    return resultado


async def buscar_precos_batch(
    termos: list[str],
    api_key: str,
    max_buscas: int = 200,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> list[ResultadoBusca]:
    resultados = []

    for i, termo in enumerate(termos):
        if i >= max_buscas:
            break
        resultado = await buscar_preco(termo, api_key, cache_dir)
        resultados.append(resultado)
        if i < len(termos) - 1 and i < max_buscas - 1:
            await asyncio.sleep(1)

    return resultados
