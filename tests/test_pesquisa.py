import json
import os
import pytest
import httpx
import respx
from pathlib import Path

from licitacao_auto.pesquisa import buscar_preco, buscar_precos_batch, _cache_path, _save_cache, _load_cache
from licitacao_auto.modelos import ResultadoBusca

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"

MOCK_BRAVE_RESPONSE = {
    "web": {
        "results": [
            {
                "title": "Caneta BIC Cristal Azul - Caixa 50un",
                "description": "R$ 59,90 a caixa com 50 unidades. Frete gratis.",
                "url": "https://www.mercadolivre.com.br/caneta-bic",
            },
            {
                "title": "Caneta esferografica azul atacado",
                "description": "A partir de R$ 0,89 unidade. Compre 100+ com desconto.",
                "url": "https://www.kalunga.com.br/caneta",
            },
        ]
    }
}


@respx.mock
@pytest.mark.asyncio
async def test_buscar_preco_retorna_resultado():
    respx.get(BRAVE_URL).mock(
        return_value=httpx.Response(200, json=MOCK_BRAVE_RESPONSE)
    )

    result = await buscar_preco("caneta esferografica azul preco atacado", api_key="test-key")

    assert isinstance(result, ResultadoBusca)
    assert len(result.resultados) == 2
    assert "Caneta BIC" in result.resultados[0]["titulo"]


@respx.mock
@pytest.mark.asyncio
async def test_buscar_preco_sem_resultados():
    respx.get(BRAVE_URL).mock(
        return_value=httpx.Response(200, json={"web": {"results": []}})
    )

    result = await buscar_preco("produto inexistente xyz123", api_key="test-key")
    assert len(result.resultados) == 0


@respx.mock
@pytest.mark.asyncio
async def test_buscar_precos_batch_respeita_limite(tmp_path):
    respx.get(BRAVE_URL).mock(
        return_value=httpx.Response(200, json=MOCK_BRAVE_RESPONSE)
    )

    termos = ["termo1", "termo2", "termo3"]
    results = await buscar_precos_batch(termos, api_key="test-key", max_buscas=2, cache_dir=tmp_path)

    assert len(results) == 2


def test_cache_salva_e_recupera(tmp_path):
    resultado = ResultadoBusca(
        termo="caneta azul",
        resultados=[{"titulo": "Caneta", "snippet": "R$1", "url": "https://x.com"}],
    )

    _save_cache(resultado, cache_dir=tmp_path)
    loaded = _load_cache("caneta azul", cache_dir=tmp_path)

    assert loaded is not None
    assert loaded.termo == "caneta azul"
    assert len(loaded.resultados) == 1
