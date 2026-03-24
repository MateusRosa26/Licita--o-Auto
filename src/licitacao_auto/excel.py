"""Excel output in JVB operational format."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import openpyxl

from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao, ResultadoBusca

COL = {
    "num": 2, "descricao": 3, "categoria": 4, "tipo": 5, "valor": 6,
    "data_limite": 7, "hora": 8, "edital": 9, "orgao": 10, "estado": 11,
    "cidade": 12, "link": 13, "me_mei": 14, "docs": 15,
    "preco_internet": 16, "link_produto": 17, "margin_rs": 18,
    "margin_pct": 19, "obs": 20,
}

HEADER_ROW = 12
DATA_START_ROW = 13

HEADERS = {
    COL["num"]: "#",
    COL["descricao"]: "Descrição",
    COL["categoria"]: "Categoria de Produtos",
    COL["tipo"]: "Tipo de Licitação",
    COL["valor"]: "Valor Indicado",
    COL["data_limite"]: "Data limite",
    COL["hora"]: "Hora",
    COL["edital"]: "Edital Nº",
    COL["orgao"]: "Orgão",
    COL["estado"]: "Estado",
    COL["cidade"]: "Cidade",
    COL["link"]: "Link da Licitação",
    COL["me_mei"]: "Preferencial ME ou MEI",
    COL["docs"]: "Documentos da Licitação",
    COL["preco_internet"]: "Preço total do produto na internet",
    COL["link_produto"]: "Link do Produto",
    COL["margin_rs"]: "Gross Margin R$",
    COL["margin_pct"]: "Gross Margin%",
    COL["obs"]: "Observações/Comentários",
}

PipelineResult = tuple[Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao, list[ResultadoBusca]]


def _extrair_melhor_url(busca_results: list[ResultadoBusca]) -> str:
    """Extract the best product URL from search results."""
    for resultado in busca_results:
        for r in resultado.resultados:
            url = r.get("url", "")
            if url:
                return url
    return ""

# Columns for Gross Margin 2 (Procurement phase) - clear formulas on new rows
COL_MARGIN2_RS = 33   # AG: Gross Margin R$ 2
COL_MARGIN2_PCT = 34  # AH: Gross Margin% 2


def gerar_planilha(
    resultados: list[PipelineResult],
    output_dir: Path,
    template_path: Path | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"licitacoes_{date.today().isoformat()}.xlsx"

    if template_path and template_path.exists():
        shutil.copy(template_path, output_path)
        wb = openpyxl.load_workbook(output_path)
        sheet_name = "Controle Tabela - UTILIZAR ESTE"
        ws = wb[sheet_name] if sheet_name in wb.sheetnames else wb.active
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Controle Tabela - UTILIZAR ESTE"
        for col, header in HEADERS.items():
            ws.cell(row=HEADER_ROW, column=col, value=header)

    resultados_sorted = sorted(
        resultados, key=lambda r: r[2].margem_total_pct, reverse=True
    )

    for i, (lic, ext, aval, busca_results) in enumerate(resultados_sorted):
        row = DATA_START_ROW + i

        ws.cell(row=row, column=COL["num"], value=i + 1)
        ws.cell(row=row, column=COL["descricao"], value=ext.resumo)
        ws.cell(row=row, column=COL["categoria"], value=ext.categoria)
        ws.cell(row=row, column=COL["tipo"], value="Pregão")
        ws.cell(row=row, column=COL["valor"], value=lic.valor_estimado)
        ws.cell(row=row, column=COL["data_limite"], value=lic.data_pregao)
        ws.cell(row=row, column=COL["hora"], value=lic.hora_pregao)
        ws.cell(row=row, column=COL["edital"], value=lic.numero)
        ws.cell(row=row, column=COL["orgao"], value=lic.orgao)
        ws.cell(row=row, column=COL["estado"], value=lic.estado)
        ws.cell(row=row, column=COL["cidade"], value=lic.cidade)
        ws.cell(row=row, column=COL["link"], value=lic.link)
        ws.cell(row=row, column=COL["me_mei"], value="Sim" if lic.preferencial_me_mei else "Não")
        ws.cell(row=row, column=COL["preco_internet"], value=aval.custo_total_estimado)

        # Link do Produto: first URL from search results
        link_produto = _extrair_melhor_url(busca_results)
        ws.cell(row=row, column=COL["link_produto"], value=link_produto)

        ws.cell(row=row, column=COL["margin_rs"], value=f"=F{row}-P{row}")
        ws.cell(row=row, column=COL["margin_pct"], value=f"=R{row}/F{row}")

        # Clear Gross Margin 2 formulas (Procurement phase - manual)
        ws.cell(row=row, column=COL_MARGIN2_RS, value=None)
        ws.cell(row=row, column=COL_MARGIN2_PCT, value=None)

        classificacao_label = {"viavel": "VIAVEL", "marginal": "MARGINAL", "inviavel": "INVIAVEL"}
        obs = f"[{classificacao_label.get(aval.classificacao, aval.classificacao)}] {aval.justificativa}"
        ws.cell(row=row, column=COL["obs"], value=obs)

    # Clear any leftover template rows after our data
    next_row = DATA_START_ROW + len(resultados_sorted)
    for row in range(next_row, next_row + 100):
        if ws.cell(row=row, column=COL["num"]).value is None and ws.cell(row=row, column=COL["valor"]).value is None:
            break
        for col in range(1, 44):
            ws.cell(row=row, column=col, value=None)

    wb.save(output_path)
    return output_path
