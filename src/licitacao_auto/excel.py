"""Excel output in JVB operational format — professional formatting."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side, numbers
from openpyxl.utils import get_column_letter

from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao, AnaliseViabilidade, ResultadoBusca

COL = {
    "num": 2, "descricao": 3, "categoria": 4, "tipo": 5, "valor": 6,
    "data_limite": 7, "hora": 8, "edital": 9, "orgao": 10, "estado": 11,
    "cidade": 12, "link": 13, "me_mei": 14, "docs": 15,
    "preco_internet": 16, "link_produto": 17, "margin_rs": 18,
    "margin_pct": 19, "obs": 20,
}

COL_WIDTHS = {
    COL["num"]: 5, COL["descricao"]: 40, COL["categoria"]: 22,
    COL["tipo"]: 18, COL["valor"]: 16, COL["data_limite"]: 14,
    COL["hora"]: 8, COL["edital"]: 28, COL["orgao"]: 30,
    COL["estado"]: 8, COL["cidade"]: 16, COL["link"]: 35,
    COL["me_mei"]: 10, COL["docs"]: 12, COL["preco_internet"]: 16,
    COL["link_produto"]: 40, COL["margin_rs"]: 16,
    COL["margin_pct"]: 12, COL["obs"]: 50,
}

HEADER_ROW = 12
DATA_START_ROW = 13

HEADERS = {
    COL["num"]: "#",
    COL["descricao"]: "Descricao",
    COL["categoria"]: "Categoria",
    COL["tipo"]: "Tipo",
    COL["valor"]: "Valor Edital (R$)",
    COL["data_limite"]: "Data Limite",
    COL["hora"]: "Hora",
    COL["edital"]: "Edital No",
    COL["orgao"]: "Orgao",
    COL["estado"]: "UF",
    COL["cidade"]: "Cidade",
    COL["link"]: "Link da Licitacao",
    COL["me_mei"]: "ME/MEI",
    COL["docs"]: "Docs",
    COL["preco_internet"]: "Custo Mercado (R$)",
    COL["link_produto"]: "Links dos Produtos",
    COL["margin_rs"]: "Margem (R$)",
    COL["margin_pct"]: "Margem (%)",
    COL["obs"]: "Analise / Observacoes",
}

COLS_TO_CLEAR = list(range(21, 43))

PipelineResult = tuple[Licitacao, ExtracaoLicitacao, AnaliseViabilidade, list[ResultadoBusca]]

# --- Styles ---
THIN_BORDER = Border(
    left=Side(style="thin", color="D0D0D0"),
    right=Side(style="thin", color="D0D0D0"),
    top=Side(style="thin", color="D0D0D0"),
    bottom=Side(style="thin", color="D0D0D0"),
)
HEADER_FONT = Font(bold=True, size=10, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
HEADER_ALIGN = Alignment(horizontal="center", vertical="center", wrap_text=True)

DATA_ALIGN = Alignment(vertical="center", wrap_text=False)
DATA_WRAP = Alignment(vertical="top", wrap_text=True)
DATA_CENTER = Alignment(horizontal="center", vertical="center")

FILL_VIAVEL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
FILL_MARGINAL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
FILL_INVIAVEL = PatternFill(start_color="FCE4EC", end_color="FCE4EC", fill_type="solid")
FILL_MAP = {"viavel": FILL_VIAVEL, "marginal": FILL_MARGINAL, "inviavel": FILL_INVIAVEL}

FONT_LINK = Font(color="0563C1", underline="single", size=9)
FONT_DATA = Font(size=9)
FONT_SMALL = Font(size=8, color="555555")

FMT_BRL = '#,##0.00'
FMT_DATE = 'DD/MM/YYYY'
FMT_TIME = 'HH:MM'
FMT_PCT = '0.0%'

MATCH_FILL = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
NO_MATCH_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")


def _build_links_produto(analise: AnaliseViabilidade) -> str:
    lines = []
    for i, item in enumerate(analise.itens, 1):
        if item.url_produto:
            lines.append(f"{i}. {item.url_produto}")
        else:
            lines.append(f"{i}. (sem resultado)")
    return "\n".join(lines)


def _apply_header_style(ws, row: int, col_start: int, col_end: int) -> None:
    for col in range(col_start, col_end + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGN
        cell.border = THIN_BORDER


def _set_col_widths(ws, widths: dict[int, int | float]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = width


def _style_data_cell(cell, fmt: str | None = None, align: Alignment | None = None,
                     font: Font | None = None) -> None:
    cell.font = font or FONT_DATA
    cell.border = THIN_BORDER
    cell.alignment = align or DATA_ALIGN
    if fmt:
        cell.number_format = fmt


def _criar_aba_detalhes(wb: openpyxl.Workbook, resultados_sorted: list[PipelineResult]) -> None:
    if "Detalhes" in wb.sheetnames:
        del wb["Detalhes"]

    ws = wb.create_sheet("Detalhes")

    headers = [
        "Edital", "#", "Descricao Original", "Item Normalizado",
        "Qtd", "Unidade", "V.Unit Edital", "V.Total Edital",
        "Produto Encontrado", "Match", "Divergencias",
        "Preco Mercado", "Margem (%)", "Confianca", "Fonte", "URL",
    ]
    widths = [22, 5, 45, 30, 7, 10, 14, 16, 30, 8, 35, 14, 11, 11, 20, 35]

    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGN
        cell.border = THIN_BORDER

    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:P1"

    row = 2
    for lic, ext, aval, _ in resultados_sorted:
        edital_id = lic.numero_controle_pncp or lic.numero

        for j, item_ext in enumerate(ext.itens):
            c = ws.cell(row=row, column=1, value=edital_id)
            _style_data_cell(c, font=FONT_SMALL)
            c = ws.cell(row=row, column=2, value=j + 1)
            _style_data_cell(c, align=DATA_CENTER)

            raw_desc = ""
            if j < len(lic.itens_raw):
                raw_desc = lic.itens_raw[j].get("descricao", "")
            c = ws.cell(row=row, column=3, value=raw_desc)
            _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

            c = ws.cell(row=row, column=4, value=item_ext.item_normalizado)
            _style_data_cell(c, align=DATA_WRAP)

            c = ws.cell(row=row, column=5, value=item_ext.quantidade)
            _style_data_cell(c, align=DATA_CENTER)

            if j < len(lic.itens_raw):
                c = ws.cell(row=row, column=6, value=lic.itens_raw[j].get("unidadeMedida", ""))
                _style_data_cell(c, align=DATA_CENTER)

            c = ws.cell(row=row, column=7, value=item_ext.valor_unitario_estimado)
            _style_data_cell(c, fmt=FMT_BRL)
            c = ws.cell(row=row, column=8, value=item_ext.valor_total_estimado)
            _style_data_cell(c, fmt=FMT_BRL)

            item_comp = None
            for ic in aval.itens:
                if ic.item_edital.lower() == item_ext.item_normalizado.lower():
                    item_comp = ic
                    break
            if not item_comp and j < len(aval.itens):
                item_comp = aval.itens[j]

            if item_comp:
                c = ws.cell(row=row, column=9, value=item_comp.produto_encontrado)
                _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

                c = ws.cell(row=row, column=10, value="Sim" if item_comp.match_confirmado else "Nao")
                _style_data_cell(c, align=DATA_CENTER)
                c.fill = MATCH_FILL if item_comp.match_confirmado else NO_MATCH_FILL

                divergencias = "\n".join(item_comp.divergencias) if item_comp.divergencias else ""
                c = ws.cell(row=row, column=11, value=divergencias)
                _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

                c = ws.cell(row=row, column=12, value=item_comp.preco_mercado_unitario)
                _style_data_cell(c, fmt=FMT_BRL)

                c = ws.cell(row=row, column=13, value=item_comp.margem_unitaria_pct / 100 if item_comp.margem_unitaria_pct else 0)
                _style_data_cell(c, fmt=FMT_PCT, align=DATA_CENTER)

                c = ws.cell(row=row, column=14, value=item_comp.confianca)
                _style_data_cell(c, align=DATA_CENTER)

                c = ws.cell(row=row, column=15, value=item_comp.fonte_preco)
                _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

                c = ws.cell(row=row, column=16, value=item_comp.url_produto)
                _style_data_cell(c, font=FONT_LINK)
            else:
                for col in range(9, 17):
                    _style_data_cell(ws.cell(row=row, column=col))

            row += 1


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

    # Header styling
    _apply_header_style(ws, HEADER_ROW, min(COL.values()), max(COL.values()))

    # Column widths
    _set_col_widths(ws, COL_WIDTHS)

    # Freeze below headers
    ws.freeze_panes = f"A{DATA_START_ROW}"

    # Auto-filter
    first_col = get_column_letter(min(COL.values()))
    last_col = get_column_letter(max(COL.values()))
    ws.auto_filter.ref = f"{first_col}{HEADER_ROW}:{last_col}{HEADER_ROW}"

    resultados_sorted = sorted(
        resultados, key=lambda r: r[2].margem_total_pct, reverse=True
    )

    for i, (lic, ext, aval, busca_results) in enumerate(resultados_sorted):
        row = DATA_START_ROW + i
        row_fill = FILL_MAP.get(aval.classificacao)

        # #
        c = ws.cell(row=row, column=COL["num"], value=i + 1)
        _style_data_cell(c, align=DATA_CENTER)

        # Descricao
        c = ws.cell(row=row, column=COL["descricao"], value=ext.resumo)
        _style_data_cell(c, align=DATA_WRAP)

        # Categoria
        c = ws.cell(row=row, column=COL["categoria"], value=ext.categoria)
        _style_data_cell(c, align=DATA_WRAP)

        # Tipo
        c = ws.cell(row=row, column=COL["tipo"], value="Pregao Eletronico")
        _style_data_cell(c, align=DATA_CENTER)

        # Valor
        c = ws.cell(row=row, column=COL["valor"], value=lic.valor_estimado)
        _style_data_cell(c, fmt=FMT_BRL)

        # Data limite
        c = ws.cell(row=row, column=COL["data_limite"], value=lic.data_pregao)
        _style_data_cell(c, fmt=FMT_DATE, align=DATA_CENTER)

        # Hora
        c = ws.cell(row=row, column=COL["hora"], value=lic.hora_pregao)
        _style_data_cell(c, fmt=FMT_TIME, align=DATA_CENTER)

        # Edital No
        c = ws.cell(row=row, column=COL["edital"], value=lic.numero_controle_pncp or lic.numero)
        _style_data_cell(c, font=FONT_SMALL)

        # Orgao
        c = ws.cell(row=row, column=COL["orgao"], value=lic.orgao)
        _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

        # Estado
        c = ws.cell(row=row, column=COL["estado"], value=lic.estado)
        _style_data_cell(c, align=DATA_CENTER)

        # Cidade
        c = ws.cell(row=row, column=COL["cidade"], value=lic.cidade)
        _style_data_cell(c)

        # Link — hyperlink
        link_url = lic.link_sistema_origem or lic.link
        c = ws.cell(row=row, column=COL["link"], value=link_url)
        _style_data_cell(c, font=FONT_LINK)
        if link_url.startswith("http"):
            c.hyperlink = link_url

        # ME/MEI
        c = ws.cell(row=row, column=COL["me_mei"], value="Sim" if lic.preferencial_me_mei else "Nao")
        _style_data_cell(c, align=DATA_CENTER)

        # Docs (empty)
        _style_data_cell(ws.cell(row=row, column=COL["docs"]))

        # Preco mercado
        c = ws.cell(row=row, column=COL["preco_internet"], value=aval.custo_total_mercado)
        _style_data_cell(c, fmt=FMT_BRL)

        # Links produto
        c = ws.cell(row=row, column=COL["link_produto"], value=_build_links_produto(aval))
        _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

        # Margin R$
        c = ws.cell(row=row, column=COL["margin_rs"], value=f"=F{row}-P{row}")
        _style_data_cell(c, fmt=FMT_BRL)

        # Margin %
        c = ws.cell(row=row, column=COL["margin_pct"], value=f"=IF(F{row}=0,0,R{row}/F{row})")
        _style_data_cell(c, fmt=FMT_PCT, align=DATA_CENTER)

        # Observacoes
        classificacao_label = {"viavel": "VIAVEL", "marginal": "MARGINAL", "inviavel": "INVIAVEL"}
        matches = sum(1 for it in aval.itens if it.match_confirmado)
        total_itens = len(aval.itens)
        obs = (
            f"[{classificacao_label.get(aval.classificacao, aval.classificacao)}] "
            f"Matches: {matches}/{total_itens} | "
            f"{aval.justificativa}"
        )
        c = ws.cell(row=row, column=COL["obs"], value=obs)
        _style_data_cell(c, align=DATA_WRAP, font=FONT_SMALL)

        # Row fill by classification
        if row_fill:
            for col in COL.values():
                ws.cell(row=row, column=col).fill = row_fill

        # Row height
        ws.row_dimensions[row].height = 45

        # Clear phase 4-5 columns
        for col in COLS_TO_CLEAR:
            ws.cell(row=row, column=col).value = ""

    # Clear leftover template rows
    next_row = DATA_START_ROW + len(resultados_sorted)
    for row in range(next_row, next_row + 200):
        has_data = any(ws.cell(row=row, column=col).value is not None for col in range(1, 44))
        if not has_data:
            break
        for col in range(1, 44):
            ws.cell(row=row, column=col).value = ""

    _criar_aba_detalhes(wb, resultados_sorted)

    wb.save(output_path)
    return output_path
