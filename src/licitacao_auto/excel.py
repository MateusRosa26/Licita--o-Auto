"""Excel output in JVB operational format."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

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
    COL["descricao"]: "Descricao",
    COL["categoria"]: "Categoria de Produtos",
    COL["tipo"]: "Tipo de Licitacao",
    COL["valor"]: "Valor Indicado",
    COL["data_limite"]: "Data limite",
    COL["hora"]: "Hora",
    COL["edital"]: "Edital No",
    COL["orgao"]: "Orgao",
    COL["estado"]: "Estado",
    COL["cidade"]: "Cidade",
    COL["link"]: "Link da Licitacao",
    COL["me_mei"]: "Preferencial ME ou MEI",
    COL["docs"]: "Documentos da Licitacao",
    COL["preco_internet"]: "Preco total do produto na internet",
    COL["link_produto"]: "Link do Produto",
    COL["margin_rs"]: "Gross Margin R$",
    COL["margin_pct"]: "Gross Margin%",
    COL["obs"]: "Observacoes/Comentarios",
}

# Columns in phases 4-5 that need to be cleared on new rows
COLS_TO_CLEAR = list(range(21, 43))

PipelineResult = tuple[Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao, list[ResultadoBusca]]


def _build_links_produto(busca_results: list[ResultadoBusca]) -> str:
    """Build numbered list of product URLs — one per search term."""
    lines = []
    for i, resultado in enumerate(busca_results, 1):
        url = ""
        for r in resultado.resultados:
            if r.get("url"):
                url = r["url"]
                break
        if url:
            lines.append(f"{i}. {url}")
        else:
            lines.append(f"{i}. (sem resultado)")
    return "\n".join(lines)


def _criar_aba_detalhes(wb: openpyxl.Workbook, resultados_sorted: list[PipelineResult]) -> None:
    """Create 'Detalhes' sheet with items per procurement."""
    if "Detalhes" in wb.sheetnames:
        del wb["Detalhes"]

    ws = wb.create_sheet("Detalhes")

    # Header
    headers = ["Edital", "Item #", "Descricao Original", "Item Normalizado",
               "Qtd", "Unidade", "Valor Unit. Edital (R$)", "Valor Total Edital (R$)",
               "Preco Mercado Unit. (R$)", "Margem Unit. (%)", "Confianca Preco", "Fonte Preco"]
    header_font = Font(bold=True)
    header_fill = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill

    row = 2
    for lic, ext, aval, _ in resultados_sorted:
        edital_id = lic.numero_controle_pncp or lic.numero

        for j, item_ext in enumerate(ext.itens):
            ws.cell(row=row, column=1, value=edital_id)
            ws.cell(row=row, column=2, value=j + 1)
            # Find matching raw item description
            raw_desc = ""
            if j < len(lic.itens_raw):
                raw_desc = lic.itens_raw[j].get("descricao", "")
            ws.cell(row=row, column=3, value=raw_desc)
            ws.cell(row=row, column=3).alignment = Alignment(wrap_text=True)
            ws.cell(row=row, column=4, value=item_ext.item_normalizado)
            ws.cell(row=row, column=5, value=item_ext.quantidade)
            if j < len(lic.itens_raw):
                ws.cell(row=row, column=6, value=lic.itens_raw[j].get("unidadeMedida", ""))
            ws.cell(row=row, column=7, value=item_ext.valor_unitario_estimado)
            ws.cell(row=row, column=8, value=item_ext.valor_total_estimado)

            # Find matching evaluated item
            item_aval = None
            for ia in aval.itens:
                if ia.item.lower() == item_ext.item_normalizado.lower():
                    item_aval = ia
                    break
            if not item_aval and j < len(aval.itens):
                item_aval = aval.itens[j]

            if item_aval:
                ws.cell(row=row, column=9, value=item_aval.preco_mercado_estimado)
                ws.cell(row=row, column=10, value=item_aval.margem_unitaria_pct)
                ws.cell(row=row, column=11, value=item_aval.confianca_preco)
                ws.cell(row=row, column=12, value=item_aval.fonte_preco)
                ws.cell(row=row, column=12).alignment = Alignment(wrap_text=True)

            row += 1

    # Auto-adjust column widths (approximate)
    col_widths = [30, 8, 50, 35, 8, 10, 18, 20, 18, 14, 14, 40]
    for i, w in enumerate(col_widths, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w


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

    wrap = Alignment(wrap_text=True, vertical="top")

    for i, (lic, ext, aval, busca_results) in enumerate(resultados_sorted):
        row = DATA_START_ROW + i

        # Phase 1: Triage
        ws.cell(row=row, column=COL["num"], value=i + 1)
        ws.cell(row=row, column=COL["descricao"], value=ext.resumo)
        ws.cell(row=row, column=COL["categoria"], value=ext.categoria)
        ws.cell(row=row, column=COL["tipo"], value="Pregao Eletronico")
        ws.cell(row=row, column=COL["valor"], value=lic.valor_estimado)
        ws.cell(row=row, column=COL["data_limite"], value=lic.data_pregao)
        ws.cell(row=row, column=COL["hora"], value=lic.hora_pregao)
        # Edital: use numeroControlePNCP (standard format)
        ws.cell(row=row, column=COL["edital"], value=lic.numero_controle_pncp or lic.numero)
        ws.cell(row=row, column=COL["orgao"], value=lic.orgao)
        ws.cell(row=row, column=COL["estado"], value=lic.estado)
        ws.cell(row=row, column=COL["cidade"], value=lic.cidade)
        ws.cell(row=row, column=COL["link"], value=lic.link_sistema_origem or lic.link)
        ws.cell(row=row, column=COL["me_mei"], value="Sim" if lic.preferencial_me_mei else "Nao")

        # Phase 2: Pricing
        ws.cell(row=row, column=COL["preco_internet"], value=aval.custo_total_estimado)
        cell_links = ws.cell(row=row, column=COL["link_produto"], value=_build_links_produto(busca_results))
        cell_links.alignment = wrap
        ws.cell(row=row, column=COL["margin_rs"], value=f"=F{row}-P{row}")
        ws.cell(row=row, column=COL["margin_pct"], value=f"=R{row}/F{row}")

        # Phase 3: Observations
        classificacao_label = {"viavel": "VIAVEL", "marginal": "MARGINAL", "inviavel": "INVIAVEL"}
        obs = f"[{classificacao_label.get(aval.classificacao, aval.classificacao)}] {aval.justificativa}"
        ws.cell(row=row, column=COL["obs"], value=obs)
        ws.cell(row=row, column=COL["obs"]).alignment = wrap

        # Clear ALL phase 4-5 columns
        for col in COLS_TO_CLEAR:
            ws.cell(row=row, column=col).value = ""

    # Clear leftover template rows
    next_row = DATA_START_ROW + len(resultados_sorted)
    for row in range(next_row, next_row + 200):
        has_data = False
        for col in range(1, 44):
            if ws.cell(row=row, column=col).value is not None:
                has_data = True
                break
        if not has_data:
            break
        for col in range(1, 44):
            ws.cell(row=row, column=col).value = ""

    # Create Detalhes sheet with items breakdown
    _criar_aba_detalhes(wb, resultados_sorted)

    wb.save(output_path)
    return output_path
