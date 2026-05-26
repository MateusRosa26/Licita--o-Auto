"""CLI entry point — orchestrates the full pipeline."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

load_dotenv()

app = typer.Typer(name="licitacao-auto", help="Analise automatizada de licitacoes brasileiras.")
console = Console()


@app.command()
def buscar(
    valor_min: float = typer.Option(10_000, help="Valor minimo do edital (R$)"),
    valor_max: float = typer.Option(40_000, help="Valor maximo do edital (R$)"),
    itens_min: int = typer.Option(1, help="Quantidade minima de itens"),
    itens_max: int = typer.Option(0, help="Quantidade maxima de itens (0 = sem limite)"),
    max_licitacoes: int = typer.Option(0, help="Maximo de licitacoes a processar (0 = sem limite)"),
    dias_min_pregao: int = typer.Option(10, help="Minimo de dias ate o pregao"),
    dias_busca: int = typer.Option(2, help="Dias pra tras para buscar"),
    uf: str | None = typer.Option(None, help="Filtrar por estado (sigla UF)"),
    excluir_srp: bool = typer.Option(True, help="Excluir licitacoes de registro de preco (SRP)"),
    max_buscas: int = typer.Option(200, help="Maximo global de buscas de preco por execucao"),
    output_dir: Path = typer.Option(Path("output"), help="Diretorio de saida"),
    template: Path | None = typer.Option(None, help="Caminho do template Excel JVB"),
) -> None:
    """Busca licitacoes, analisa margem e gera planilha."""
    asyncio.run(
        _pipeline(
            valor_min=valor_min,
            valor_max=valor_max,
            itens_min=itens_min,
            itens_max=itens_max,
            max_licitacoes=max_licitacoes,
            dias_min_pregao=dias_min_pregao,
            dias_busca=dias_busca,
            uf=uf,
            excluir_srp=excluir_srp,
            max_buscas=max_buscas,
            output_dir=output_dir,
            template=template,
        )
    )


async def _pipeline(
    valor_min: float,
    valor_max: float,
    itens_min: int,
    itens_max: int,
    max_licitacoes: int,
    dias_min_pregao: int,
    dias_busca: int,
    uf: str | None,
    excluir_srp: bool,
    max_buscas: int,
    output_dir: Path,
    template: Path | None,
) -> None:
    """Full pipeline: collect -> extract -> search -> compare -> excel."""
    import os
    from anthropic import AsyncAnthropic
    from licitacao_auto.pncp import (
        PNCPClient, buscar_licitacoes, filtrar_licitacoes,
        buscar_itens_batch, eh_licitacao_material,
    )
    from licitacao_auto.extracao import extrair_itens
    from licitacao_auto.pesquisa import buscar_precos_batch
    from licitacao_auto.agente_precos import analisar_viabilidade
    from licitacao_auto.excel import gerar_planilha

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Conectando ao PNCP (browser)...", total=None)

        async with PNCPClient() as pncp:
            progress.update(task, description="Buscando licitacoes no PNCP...")
            licitacoes = await buscar_licitacoes(pncp, dias_busca=dias_busca)
            licitacoes = filtrar_licitacoes(
                licitacoes,
                valor_min=valor_min,
                valor_max=valor_max,
                dias_min_pregao=dias_min_pregao,
                uf=uf,
                excluir_srp=excluir_srp,
            )
            progress.update(task, description=f"Encontradas {len(licitacoes)} licitacoes apos filtros basicos")

            if not licitacoes:
                console.print("[yellow]Nenhuma licitacao encontrada com os filtros informados.[/yellow]")
                return

            progress.update(task, description=f"Carregando itens de {len(licitacoes)} licitacoes...")
            await buscar_itens_batch(licitacoes, pncp)

        antes = len(licitacoes)
        licitacoes = [lic for lic in licitacoes if eh_licitacao_material(lic)]
        licitacoes = [lic for lic in licitacoes if len(lic.itens_raw) >= itens_min]
        if itens_max > 0:
            licitacoes = [lic for lic in licitacoes if len(lic.itens_raw) <= itens_max]
        descartadas = antes - len(licitacoes)
        if descartadas:
            progress.update(task, description=f"Descartadas {descartadas} licitacoes (servico, itens ou SRP)")

        if not licitacoes:
            console.print("[yellow]Nenhuma licitacao de material encontrada.[/yellow]")
            return

        if max_licitacoes > 0 and len(licitacoes) > max_licitacoes:
            licitacoes = licitacoes[:max_licitacoes]

        progress.update(task, description=f"{len(licitacoes)} licitacoes de material para analisar")

        claude_client = AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
        brave_key = os.environ.get("BRAVE_API_KEY", "")

        resultados = []
        buscas_restantes = max_buscas
        for i, lic in enumerate(licitacoes):
            progress.update(task, description=f"Analisando licitacao {i+1}/{len(licitacoes)}...")

            try:
                extracao = await extrair_itens(lic, client=claude_client)
            except Exception as e:
                console.print(f"[red]Erro ao extrair itens de {lic.numero}: {e}[/red]")
                continue

            termos = [item.termo_busca for item in extracao.itens]
            progress.update(
                task,
                description=f"Pesquisando precos ({len(termos)} itens) - licitacao {i+1}/{len(licitacoes)}",
            )
            busca = await buscar_precos_batch(termos, api_key=brave_key, max_buscas=max(0, buscas_restantes))
            buscas_restantes -= len(busca)

            progress.update(task, description=f"Comparando precos e especificacoes - licitacao {i+1}/{len(licitacoes)}")
            try:
                avaliacao = await analisar_viabilidade(extracao, busca, client=claude_client)
            except Exception as e:
                console.print(f"[red]Erro ao avaliar margem de {lic.numero}: {e}[/red]")
                continue

            resultados.append((lic, extracao, avaliacao, busca))

        if not resultados:
            console.print("[yellow]Nenhuma licitacao processada com sucesso.[/yellow]")
            return

        progress.update(task, description="Gerando planilha...")
        output_path = gerar_planilha(
            resultados=resultados,
            output_dir=output_dir,
            template_path=template,
        )

    viaveis = sum(1 for _, _, a, _ in resultados if a.classificacao == "viavel")
    marginais = sum(1 for _, _, a, _ in resultados if a.classificacao == "marginal")
    inviaveis = sum(1 for _, _, a, _ in resultados if a.classificacao == "inviavel")

    console.print(f"\n[bold green]Planilha gerada:[/bold green] {output_path}")
    console.print(f"  Viaveis: {viaveis} | Marginais: {marginais} | Inviaveis: {inviaveis}")
    console.print(f"  Total processadas: {len(resultados)}/{len(licitacoes)}")
