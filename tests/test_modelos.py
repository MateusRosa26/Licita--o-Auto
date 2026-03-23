from datetime import datetime, time


def test_licitacao_model_creation():
    from licitacao_auto.modelos import Licitacao

    lic = Licitacao(
        numero="PE 023/2026",
        orgao="Prefeitura de Campinas",
        valor_estimado=25000.00,
        data_pregao=datetime(2026, 4, 10),
        hora_pregao=time(8, 30),
        link="https://pncp.gov.br/app/editais/12345",
        estado="SP",
        cidade="Campinas",
        preferencial_me_mei=True,
        objeto="Aquisicao de material de escritorio",
        itens_raw=[],
    )
    assert lic.numero == "PE 023/2026"
    assert lic.valor_estimado == 25000.00


def test_item_extraido_model():
    from licitacao_auto.modelos import ItemExtraido

    item = ItemExtraido(
        item_original="Material caneta esferografica azul",
        item_normalizado="Caneta esferografica azul",
        termo_busca="caneta esferografica azul preco atacado",
        quantidade=500,
        valor_unitario_estimado=2.50,
        valor_total_estimado=1250.00,
    )
    assert item.item_normalizado == "Caneta esferografica azul"
    assert item.valor_total_estimado == 1250.00


def test_item_avaliado_model():
    from licitacao_auto.modelos import ItemAvaliado

    item = ItemAvaliado(
        item="Caneta esferografica azul",
        valor_edital_unitario=2.50,
        preco_mercado_estimado=1.20,
        fonte_preco="Mercado Livre - Caixa 50un por R$60",
        margem_unitaria_pct=52.0,
        confianca_preco="alta",
    )
    assert item.confianca_preco == "alta"


def test_avaliacao_licitacao_model():
    from licitacao_auto.modelos import AvaliacaoLicitacao, ItemAvaliado

    av = AvaliacaoLicitacao(
        itens=[
            ItemAvaliado(
                item="Caneta",
                valor_edital_unitario=2.50,
                preco_mercado_estimado=1.20,
                fonte_preco="ML",
                margem_unitaria_pct=52.0,
                confianca_preco="alta",
            )
        ],
        valor_total_edital=25000.00,
        custo_total_estimado=14000.00,
        margem_total_pct=44.0,
        classificacao="viavel",
        justificativa="Boa margem.",
    )
    assert av.classificacao == "viavel"


def test_classificacao_enum_validation():
    from licitacao_auto.modelos import AvaliacaoLicitacao, ItemAvaliado
    from pydantic import ValidationError
    import pytest

    with pytest.raises(ValidationError):
        AvaliacaoLicitacao(
            itens=[],
            valor_total_edital=1000,
            custo_total_estimado=500,
            margem_total_pct=50.0,
            classificacao="invalido",
            justificativa="test",
        )


def test_confianca_preco_enum_validation():
    from licitacao_auto.modelos import ItemAvaliado
    from pydantic import ValidationError
    import pytest

    with pytest.raises(ValidationError):
        ItemAvaliado(
            item="Test",
            valor_edital_unitario=1.0,
            preco_mercado_estimado=0.5,
            fonte_preco="test",
            margem_unitaria_pct=50.0,
            confianca_preco="invalido",
        )


def test_resultado_busca_model():
    from licitacao_auto.modelos import ResultadoBusca

    r = ResultadoBusca(
        termo="caneta azul preco atacado",
        resultados=[
            {"titulo": "Caneta BIC", "snippet": "R$ 1,20 un", "url": "https://ml.com/123"}
        ],
    )
    assert len(r.resultados) == 1


def test_extracao_licitacao_model():
    from licitacao_auto.modelos import ExtracaoLicitacao, ItemExtraido

    ext = ExtracaoLicitacao(
        itens=[
            ItemExtraido(
                item_original="caneta",
                item_normalizado="Caneta",
                termo_busca="caneta preco",
                quantidade=10,
                valor_unitario_estimado=1.0,
                valor_total_estimado=10.0,
            )
        ],
        valor_total_edital=10.0,
        resumo="Material escritorio",
        categoria="Material de Escritorio",
    )
    assert ext.categoria == "Material de Escritorio"
