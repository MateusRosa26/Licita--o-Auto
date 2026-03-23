# Licitacao Auto — Design Spec

**Data:** 2026-03-23
**Status:** Aprovado

## Objetivo

Automacao para buscar licitacoes de aquisicao no PNCP, extrair itens via LLM, pesquisar precos de mercado, calcular margem de lucro ponderada e gerar planilha Excel no formato operacional da JVB.

## Arquitetura

```
CLI (typer) → Coleta (PNCP API) → Extração (Claude Haiku) → Pesquisa (Brave Search) → Avaliação (Claude Haiku) → Excel (openpyxl)
```

Cada etapa eh um modulo independente. O script Python eh o orquestrador; o LLM eh o cerebro.

## Etapa 1: Coleta (PNCP API)

- Endpoint: `https://pncp.gov.br/api/` — consulta contratacoes
- Filtra por `tipoContratacao` = aquisicao
- Paginacao automatica

### Filtros CLI

| Parametro | Default | Descricao |
|-----------|---------|-----------|
| `--valor-min` | 10.000 | Valor minimo do edital (R$) |
| `--valor-max` | 40.000 | Valor maximo do edital (R$) |
| `--itens-min` | 1 | Quantidade minima de itens |
| `--dias-min-pregao` | 10 | Minimo de dias ate o pregao |
| `--dias-busca` | 2 | Dias pra tras para buscar licitacoes novas |

### Output

Lista de dicts com: numero, orgao, valor estimado, itens, data do pregao, link do edital, estado, cidade, preferencial ME/MEI.

## Etapa 2: Extracao de Itens (Claude Haiku)

Recebe JSON bruto de cada licitacao. Retorna JSON estruturado via tool_use:

```json
{
  "itens": [
    {
      "item_original": "Material de expediente tipo caneta esferografica azul...",
      "item_normalizado": "Caneta esferografica azul",
      "termo_busca": "caneta esferografica azul preco atacado",
      "quantidade": 500,
      "valor_unitario_estimado": 2.50,
      "valor_total_estimado": 1250.00
    }
  ],
  "valor_total_edital": 25000.00,
  "resumo": "Aquisicao de material de escritorio para secretaria municipal"
}
```

### Decisoes

- Claude Haiku (barato, rapido, suficiente para extracao estruturada)
- Structured output via tool_use para garantir JSON valido
- Batch quando possivel para reduzir custo
- `termo_busca` otimizado pelo Claude (inclui "preco atacado")

## Etapa 3: Pesquisa de Precos (Brave Search API)

- Plano gratuito: 2.000 buscas/mes
- Para cada `termo_busca`, busca top 5 resultados (titulo, snippet, URL)
- Nao parseia precos — apenas coleta resultados brutos para o Claude interpretar
- Rate limiting: 1s entre buscas
- Cache local: JSON por dia, evita rebuscar o mesmo termo

## Etapa 4: Avaliacao de Margem (Claude Haiku)

Recebe itens extraidos + resultados de busca. Retorna:

```json
{
  "itens": [
    {
      "item": "Caneta esferografica azul",
      "valor_edital_unitario": 2.50,
      "preco_mercado_estimado": 1.20,
      "fonte_preco": "Mercado Livre - Caixa 50un por R$60",
      "margem_unitaria_pct": 52.0,
      "confianca_preco": "alta"
    }
  ],
  "valor_total_edital": 25000.00,
  "custo_total_estimado": 14000.00,
  "margem_total_pct": 44.0,
  "classificacao": "viavel",
  "justificativa": "3 de 5 itens com margem acima de 20%. Margem ponderada total de 44%."
}
```

### Classificacao

| Label | Margem total |
|-------|-------------|
| `viavel` | >= 10% |
| `marginal` | 5% a 10% |
| `inviavel` | < 5% |

### Confianca do Preco

- `alta` — preco direto em loja/atacado
- `media` — referencias encontradas mas estimativa necessaria
- `baixa` — poucos resultados, preco incerto

## Etapa 5: Output (Excel)

Gera arquivo `licitacoes_YYYY-MM-DD.xlsx` no formato operacional JVB.

### Mapeamento de colunas

O script preenche automaticamente as fases 1-3 da planilha:

**Fase 1 — Triagem (automatico):**
- `#` — numero sequencial
- `Descricao` — resumo gerado pelo Claude
- `Categoria de Produtos` — inferida pelo Claude
- `Tipo de Licitacao` — "Pregao"
- `Valor Indicado` — valor total do edital
- `Data limite` — data do pregao
- `Hora` — hora do pregao
- `Edital No` — numero do edital
- `Orgao` — orgao licitante
- `Estado` — UF
- `Cidade` — municipio
- `Link da Licitacao` — link PNCP
- `Preferencial ME ou MEI` — se aplicavel

**Fase 2 — Pesquisa de preco (automatico):**
- `Preco total do produto na internet` — custo total estimado
- `Link do Produto` — fonte principal do preco
- `Gross Margin R$` — formula `=F-P`
- `Gross Margin%` — formula `=R/F`

**Fase 3 — Observacoes (automatico):**
- `Observacoes/Comentarios` — justificativa do Claude + classificacao

**Fases 4-5 — Revisao e Procurement (manual):**
Todas as colunas restantes ficam em branco para preenchimento manual.

### Formato

- Mesma aba "Controle Tabela - UTILIZAR ESTE"
- Cabecalho na linha 12, dados a partir da linha 13
- Legenda nas linhas 2-6 preservada
- Formulas de margem preservadas (nao valores fixos)
- Arquivo novo por execucao (nao sobrescreve)

## Estrutura do Projeto

```
licitacao-auto/
├── pyproject.toml
├── .env.example
├── src/
│   └── licitacao_auto/
│       ├── __init__.py
│       ├── cli.py          # entry point (typer)
│       ├── pncp.py         # coleta PNCP API + filtros
│       ├── analise.py      # Claude: extracao + avaliacao
│       ├── pesquisa.py     # Brave Search: precos
│       ├── excel.py        # geracao planilha formato JVB
│       └── modelos.py      # dataclasses/Pydantic models
├── cache/                  # cache local (gitignored)
└── output/                 # planilhas geradas (gitignored)
```

## Stack

- Python 3.12+
- httpx — chamadas HTTP
- anthropic SDK — Claude Haiku
- Brave Search API — pesquisa de precos
- openpyxl — Excel
- typer — CLI
- pydantic — modelos de dados

## API Keys

- `ANTHROPIC_API_KEY` — Claude
- `BRAVE_API_KEY` — Brave Search

Configuradas por ultimo. Desenvolvimento usa mocks/fixtures.

## Criterio de Viabilidade

Margem ponderada sobre o valor total do edital:
- Minimo: ~10% de lucro
- Faixa ideal: 5-30%
- Avaliacao considera margem total, nao por item (itens sem margem podem ser compensados por itens com margem alta)

## Modo de Execucao

- Sob demanda (CLI)
- Operado pelo usuario (perfil tecnico)
- Futuro: possivel automacao com cron
