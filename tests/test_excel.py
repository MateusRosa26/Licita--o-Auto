import pytest
from datetime import datetime, time
from pathlib import Path
import openpyxl

from licitacao_auto.excel import gerar_planilha
from licitacao_auto.modelos import (
    Licitacao, ExtracaoLicitacao, ItemExtraido,
    AvaliacaoLicitacao, ItemAvaliado, ResultadoBusca,
)


def _make_pipeline_result():
    licitacao = Licitacao(
        numero="PE 001/2026",
        orgao="Prefeitura de Campinas",
        valor_estimado=25000.00,
        data_pregao=datetime(2026, 4, 10, 8, 30),
        hora_pregao=time(8, 30),
        link="https://pncp.gov.br/app/editais/12345",
        estado="SP",
        cidade="Campinas",
        preferencial_me_mei=True,
        objeto="Aquisicao de material de escritorio",
    )
    extracao = ExtracaoLicitacao(
        itens=[
            ItemExtraido(
                item_original="caneta azul",
                item_normalizado="Caneta esferografica azul",
                termo_busca="caneta preco",
                quantidade=500,
                valor_unitario_estimado=2.50,
                valor_total_estimado=1250.00,
            )
        ],
        valor_total_edital=25000.00,
        resumo="Material de escritorio para secretaria",
        categoria="Material de Escritorio",
    )
    avaliacao = AvaliacaoLicitacao(
        itens=[
            ItemAvaliado(
                item="Caneta esferografica azul",
                valor_edital_unitario=2.50,
                preco_mercado_estimado=1.20,
                fonte_preco="Mercado Livre",
                margem_unitaria_pct=52.0,
                confianca_preco="alta",
            )
        ],
        valor_total_edital=25000.00,
        custo_total_estimado=14000.00,
        margem_total_pct=44.0,
        classificacao="viavel",
        justificativa="Boa margem em todos os itens.",
    )
    busca = [
        ResultadoBusca(
            termo="caneta preco",
            resultados=[
                {"titulo": "Caneta BIC", "snippet": "R$1,20", "url": "https://www.mercadolivre.com.br/caneta-bic-123"}
            ],
        )
    ]
    return licitacao, extracao, avaliacao, busca


def test_gerar_planilha_cria_arquivo(tmp_path):
    lic, ext, aval, busca = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval, busca)],
        output_dir=tmp_path,
        template_path=None,
    )
    assert output_path.exists()
    assert output_path.suffix == ".xlsx"


def test_gerar_planilha_cabecalho_na_linha_12(tmp_path):
    lic, ext, aval, busca = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval, busca)],
        output_dir=tmp_path,
        template_path=None,
    )
    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    assert ws.cell(row=12, column=2).value == "#"
    assert ws.cell(row=12, column=3).value == "Descrição"
    assert ws.cell(row=12, column=6).value == "Valor Indicado"


def test_gerar_planilha_dados_na_linha_13(tmp_path):
    lic, ext, aval, busca = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval, busca)],
        output_dir=tmp_path,
        template_path=None,
    )
    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    assert ws.cell(row=13, column=2).value == 1
    assert ws.cell(row=13, column=6).value == 25000.00
    assert ws.cell(row=13, column=10).value == "Prefeitura de Campinas"
    assert ws.cell(row=13, column=11).value == "SP"


def test_gerar_planilha_formulas_margem(tmp_path):
    lic, ext, aval, busca = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval, busca)],
        output_dir=tmp_path,
        template_path=None,
    )
    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    assert ws.cell(row=13, column=18).value == "=F13-P13"
    assert ws.cell(row=13, column=19).value == "=R13/F13"


def test_gerar_planilha_preco_internet(tmp_path):
    lic, ext, aval, busca = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval, busca)],
        output_dir=tmp_path,
        template_path=None,
    )
    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    assert ws.cell(row=13, column=16).value == 14000.00


def test_gerar_planilha_com_template(tmp_path):
    template_path = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Controle Tabela - UTILIZAR ESTE"
    ws.cell(row=2, column=4, value="LEGENDA")
    ws.cell(row=3, column=4, value="Quazy")
    wb.save(template_path)

    lic, ext, aval, busca = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval, busca)],
        output_dir=tmp_path,
        template_path=template_path,
    )
    wb = openpyxl.load_workbook(output_path)
    ws = wb["Controle Tabela - UTILIZAR ESTE"]
    assert ws.cell(row=2, column=4).value == "LEGENDA"
    assert ws.cell(row=13, column=6).value == 25000.00
