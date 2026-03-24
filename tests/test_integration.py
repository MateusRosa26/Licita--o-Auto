"""Integration test — only runs when API keys are available."""

import os
import pytest
from pathlib import Path

pytestmark = pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY") or not os.environ.get("BRAVE_API_KEY"),
    reason="API keys not set",
)


@pytest.mark.asyncio
async def test_full_pipeline_single_licitacao(tmp_path):
    from datetime import datetime, time
    from licitacao_auto.modelos import Licitacao
    from licitacao_auto.extracao import extrair_itens
    from licitacao_auto.pesquisa import buscar_precos_batch
    from licitacao_auto.avaliacao import avaliar_margem
    from licitacao_auto.excel import gerar_planilha

    lic = Licitacao(
        numero="TEST-001/2026",
        orgao="Orgao Teste",
        valor_estimado=20000.00,
        data_pregao=datetime(2026, 5, 1, 8, 30),
        hora_pregao=time(8, 30),
        link="https://pncp.gov.br/test",
        estado="SP",
        cidade="Campinas",
        preferencial_me_mei=False,
        objeto="Aquisicao de 100 resmas de papel A4 e 50 cartuchos de toner HP",
        itens_raw=[
            {"descricao": "Resma papel A4 75g 500 folhas", "quantidade": 100, "valorUnitarioEstimado": 25.00},
            {"descricao": "Cartucho toner HP CF258A", "quantidade": 50, "valorUnitarioEstimado": 350.00},
        ],
    )

    brave_key = os.environ["BRAVE_API_KEY"]

    # Extract
    extracao = await extrair_itens(lic)
    assert len(extracao.itens) >= 1

    # Search
    termos = [item.termo_busca for item in extracao.itens]
    busca = await buscar_precos_batch(termos, api_key=brave_key, cache_dir=tmp_path / "cache")
    assert len(busca) >= 1

    # Evaluate
    avaliacao = await avaliar_margem(extracao, busca)
    assert avaliacao.classificacao in ("viavel", "marginal", "inviavel")

    # Excel
    output = gerar_planilha(
        resultados=[(lic, extracao, avaliacao)],
        output_dir=tmp_path / "output",
    )
    assert output.exists()
