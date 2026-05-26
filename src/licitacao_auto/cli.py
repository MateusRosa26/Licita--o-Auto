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
    dias_min_pregao: int = typer.Option(10, help="Minimo de dias ate o pregao"),
    dias_busca: int = typer.Option(2, help="Dias pra tras para buscar"),
    uf: str | None = typer.Option(None, help="Filtrar por estado (sigla UF)"),
    max_buscas: int = typer.Option(200, help="Maximo de buscas de preco por execucao"),
    output_dir: Path = typer.Option(Path("output"), help="Diretorio de saida"),
    template: Path | None = typer.Option(None, help="Caminho do template Excel JVB"),
) -> None:
    """Busca licitacoes, analisa margem e gera planilha."""
    asyncio.run(
        _pipeline(
            valor_min=valor_min,
            valor_max=valor_max,
            itens_min=itens_min,
            dias_min_pregao=dias_min_pregao,
            dias_busca=dias_busca,
            uf=uf,
            max_buscas=max_buscas,
            output_dir=output_dir,
            template=template,
        )
    )


async def _pipeline(
    valor_min: float,
    valor_max: float,
    itens_min: int,
    dias_min_pregao: int,
    dias_busca: int,
    uf: str | None,
    max_buscas: int,
    output_dir: Path,
    template: Path | None,
) -> None:
    """Full pipeline: collect -> extract -> search -> evaluate -> excel."""
    import os
    from anthropic import AsyncAnthropic
    from licitacao_auto.pncp import (
        buscar_licitacoes, filtrar_licitacoes, buscar_itens_licitacao,
        buscar_link_edital, eh_licitacao_material,
    )
    from licitacao_auto.extracao import extrair_itens
    from licitacao_auto.pesquisa import buscar_precos_batch
    from licitacao_auto.avaliacao import avaliar_margem
    from licitacao_auto.excel import gerar_planilha

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Buscando licitacoes no PNCP...", total=None)
        licitacoes = await buscar_licitacoes(dias_busca=dias_busca)
        licitacoes = filtrar_licitacoes(
            licitacoes,
            valor_min=valor_min,
            valor_max=valor_max,
            itens_min=itens_min,
            dias_min_pregao=dias_min_pregao,
            uf=uf,
        )
        progress.update(task, description=f"Encontradas {len(licitacoes)} licitacoes apos filtros basicos")

        if not licitacoes:
            console.print("[yellow]Nenhuma licitacao encontrada com os filtros informados.[/yellow]")
            return

        import httpx
        progress.update(task, description=f"Carregando itens e links de {len(licitacoes)} licitacoes...")
        async with httpx.AsyncClient(timeout=60) as http_client:
            for j, lic in enumerate(licitacoes):
                progress.update(task, description=f"Carregando itens/links {j+1}/{len(licitacoes)}...")
                lic.itens_raw = await buscar_itens_licitacao(lic, client=http_client)
                lic.link_sistema_origem = await buscar_link_edital(lic, client=http_client)

        antes = len(licitacoes)
        licitacoes = [lic for lic in licitacoes if eh_licitacao_material(lic)]
        descartadas = antes - len(licitacoes)
        if descartadas:
            progress.update(task, description=f"Descartadas {descartadas} licitacoes de servico")

        if not licitacoes:
            console.print("[yellow]Nenhuma licitacao de material encontrada.[/yellow]")
            return

        progress.update(task, description=f"{len(licitacoes)} licitacoes de material para analisar")

        claude_client = AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
        brave_key = os.environ.get("BRAVE_API_KEY", "")

        resultados = []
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
            busca = await buscar_precos_batch(termos, api_key=brave_key, max_buscas=max_buscas)

            progress.update(task, description=f"Avaliando margem - licitacao {i+1}/{len(licitacoes)}")
            try:
                avaliacao = await avaliar_margem(extracao, busca, client=claude_client)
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
