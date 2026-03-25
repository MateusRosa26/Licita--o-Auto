"""Excel output in JVB operational format."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment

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
COLS_TO_CLEAR = list(range(21, 43))  # cols U through AQ (all phase 4-5 columns)

PipelineResult = tuple[Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao, list[ResultadoBusca]]


def _build_descricao(ext: ExtracaoLicitacao) -> str:
    """Build description with summary + numbered item list."""
    lines = [ext.resumo]
    if ext.itens:
        lines.append("")
        lines.append("ITENS:")
        for j, it in enumerate(ext.itens, 1):
            lines.append(
                f"{j}. {it.item_normalizado} | Qtd: {it.quantidade} | "
                f"Unit: R${it.valor_unitario_estimado:,.2f} | "
                f"Total: R${it.valor_total_estimado:,.2f}"
            )
    return "\n".join(lines)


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

        # Phase 1: Triage
        ws.cell(row=row, column=COL["num"], value=i + 1)
        cell_desc = ws.cell(row=row, column=COL["descricao"], value=_build_descricao(ext))
        cell_desc.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=row, column=COL["categoria"], value=ext.categoria)
        ws.cell(row=row, column=COL["tipo"], value="Pregao")
        ws.cell(row=row, column=COL["valor"], value=lic.valor_estimado)
        ws.cell(row=row, column=COL["data_limite"], value=lic.data_pregao)
        ws.cell(row=row, column=COL["hora"], value=lic.hora_pregao)
        ws.cell(row=row, column=COL["edital"], value=lic.numero)
        ws.cell(row=row, column=COL["orgao"], value=lic.orgao)
        ws.cell(row=row, column=COL["estado"], value=lic.estado)
        ws.cell(row=row, column=COL["cidade"], value=lic.cidade)
        ws.cell(row=row, column=COL["link"], value=lic.link)
        ws.cell(row=row, column=COL["me_mei"], value="Sim" if lic.preferencial_me_mei else "Nao")

        # Phase 2: Pricing
        ws.cell(row=row, column=COL["preco_internet"], value=aval.custo_total_estimado)
        cell_links = ws.cell(row=row, column=COL["link_produto"], value=_build_links_produto(busca_results))
        cell_links.alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row=row, column=COL["margin_rs"], value=f"=F{row}-P{row}")
        ws.cell(row=row, column=COL["margin_pct"], value=f"=R{row}/F{row}")

        # Phase 3: Observations
        classificacao_label = {"viavel": "VIAVEL", "marginal": "MARGINAL", "inviavel": "INVIAVEL"}
        obs = f"[{classificacao_label.get(aval.classificacao, aval.classificacao)}] {aval.justificativa}"
        ws.cell(row=row, column=COL["obs"], value=obs)

        # Clear ALL phase 4-5 columns (Revisao Admin/Fin, Procurement, Gross Margin 2, etc.)
        for col in COLS_TO_CLEAR:
            ws.cell(row=row, column=col).value = ""

    # Clear any leftover template rows after our data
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

    wb.save(output_path)
    return output_path
