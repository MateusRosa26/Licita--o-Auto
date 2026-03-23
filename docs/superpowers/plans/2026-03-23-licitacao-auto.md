# Licitacao Auto — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python CLI that fetches Brazilian government procurements from PNCP, analyzes profitability via Claude + web search, and outputs an Excel report in JVB operational format.

**Architecture:** Pipeline of 5 independent modules: PNCP collection → Claude extraction → Brave Search pricing → Claude margin evaluation → Excel output. Each module has its own file, Pydantic models define the data contracts between them.

**Tech Stack:** Python 3.12+, httpx, anthropic SDK, Brave Search API, openpyxl, typer, pydantic, rich (progress), pytest

**Spec:** `docs/superpowers/specs/2026-03-23-licitacao-auto-design.md`

---

## File Structure

```
src/licitacao_auto/
├── __init__.py          # package init
├── cli.py               # typer CLI entry point, orchestrates pipeline
├── modelos.py           # Pydantic models (data contracts between modules)
├── pncp.py              # PNCP API client + client-side filters
├── extracao.py          # Claude: extract/normalize items from procurement
├── pesquisa.py          # Brave Search: market price lookup + cache
├── avaliacao.py         # Claude: margin evaluation per procurement
└── excel.py             # Excel generation from JVB template

tests/
├── conftest.py          # shared fixtures (sample PNCP responses, etc.)
├── test_modelos.py      # model validation tests
├── test_pncp.py         # PNCP client tests (mocked HTTP)
├── test_extracao.py     # extraction tests (mocked Claude)
├── test_pesquisa.py     # search tests (mocked Brave API)
├── test_avaliacao.py    # evaluation tests (mocked Claude)
├── test_excel.py        # Excel output tests
└── test_cli.py          # CLI integration tests
```

---

### Task 1: Project Scaffolding

**Files:**
- Create: `pyproject.toml`
- Create: `.env.example`
- Create: `.gitignore`
- Create: `src/licitacao_auto/__init__.py`

- [ ] **Step 1: Create pyproject.toml**

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "licitacao-auto"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "httpx>=0.27",
    "anthropic>=0.42",
    "openpyxl>=3.1",
    "typer>=0.15",
    "pydantic>=2.10",
    "rich>=13.9",
    "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.24",
    "respx>=0.22",
]

[project.scripts]
licitacao-auto = "licitacao_auto.cli:app"
```

- [ ] **Step 2: Create .env.example**

```
ANTHROPIC_API_KEY=sk-ant-...
BRAVE_API_KEY=BSA...
```

- [ ] **Step 3: Create .gitignore**

```
__pycache__/
*.pyc
.env
cache/
output/
*.egg-info/
dist/
.venv/
```

- [ ] **Step 4: Create src/licitacao_auto/__init__.py**

```python
"""Licitacao Auto — Automated procurement analysis pipeline."""
```

- [ ] **Step 5: Create venv and install**

Run: `python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[dev]"`
Expected: Successful install, `licitacao-auto --help` shows typer default (will fail until cli.py exists, that's ok)

- [ ] **Step 6: Create output and cache dirs**

Run: `mkdir -p cache output`

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml .env.example .gitignore src/ cache/.gitkeep output/.gitkeep
git commit -m "feat: scaffold project with dependencies"
```

---

### Task 2: Pydantic Models (Data Contracts)

**Files:**
- Create: `src/licitacao_auto/modelos.py`
- Create: `tests/test_modelos.py`

- [ ] **Step 1: Write failing test for models**

```python
# tests/test_modelos.py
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
            classificacao="invalido",  # not in enum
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_modelos.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'licitacao_auto.modelos'`

- [ ] **Step 3: Implement models**

```python
# src/licitacao_auto/modelos.py
"""Data models — contracts between pipeline stages."""

from __future__ import annotations

from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel


class Licitacao(BaseModel):
    """Raw procurement data from PNCP."""

    numero: str
    orgao: str
    valor_estimado: float
    data_pregao: datetime
    hora_pregao: time | None = None
    link: str
    estado: str
    cidade: str
    preferencial_me_mei: bool = False
    objeto: str
    itens_raw: list[dict] = []


class ItemExtraido(BaseModel):
    """Single item extracted and normalized by Claude."""

    item_original: str
    item_normalizado: str
    termo_busca: str
    quantidade: int
    valor_unitario_estimado: float
    valor_total_estimado: float


class ExtracaoLicitacao(BaseModel):
    """Claude extraction output for one procurement."""

    itens: list[ItemExtraido]
    valor_total_edital: float
    resumo: str
    categoria: str


class ResultadoBusca(BaseModel):
    """Search results for one item."""

    termo: str
    resultados: list[dict]


class ItemAvaliado(BaseModel):
    """Single item after margin evaluation."""

    item: str
    valor_edital_unitario: float
    preco_mercado_estimado: float
    fonte_preco: str
    margem_unitaria_pct: float
    confianca_preco: Literal["alta", "media", "baixa", "sem_dados"]


class AvaliacaoLicitacao(BaseModel):
    """Claude margin evaluation output for one procurement."""

    itens: list[ItemAvaliado]
    valor_total_edital: float
    custo_total_estimado: float
    margem_total_pct: float
    classificacao: Literal["viavel", "marginal", "inviavel"]
    justificativa: str
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_modelos.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/modelos.py tests/test_modelos.py
git commit -m "feat: add Pydantic data models for pipeline stages"
```

---

### Task 3: PNCP API Client

**Files:**
- Create: `src/licitacao_auto/pncp.py`
- Create: `tests/conftest.py`
- Create: `tests/test_pncp.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/conftest.py
import pytest


SAMPLE_PNCP_RESPONSE = {
    "data": [
        {
            "numeroControlePNCP": "12345678000100-1-000001/2026",
            "orgaoEntidade": {
                "razaoSocial": "Prefeitura Municipal de Campinas",
                "uf": "SP",
                "municipio": "Campinas",
            },
            "valorTotalEstimado": 25000.00,
            "dataEncerramentoProposta": "2026-04-10T08:30:00",
            "objetoCompra": "Aquisicao de material de escritorio para secretaria",
            "linkSistemaOrigem": "https://pncp.gov.br/app/editais/12345",
            "modalidadeNome": "Pregão Eletrônico",
            "amparoLegal": {"nome": "Lei 14.133/2021"},
            "informacaoComplementar": "Exclusivo ME/EPP",
            "numeroCompra": "000001/2026",
            "anoCompra": 2026,
        },
        {
            "numeroControlePNCP": "98765432000100-1-000002/2026",
            "orgaoEntidade": {
                "razaoSocial": "Secretaria de Saude RJ",
                "uf": "RJ",
                "municipio": "Rio de Janeiro",
            },
            "valorTotalEstimado": 5000.00,
            "dataEncerramentoProposta": "2026-04-15T14:00:00",
            "objetoCompra": "Servico de manutencao predial",
            "linkSistemaOrigem": "https://pncp.gov.br/app/editais/67890",
            "modalidadeNome": "Pregão Eletrônico",
            "amparoLegal": {"nome": "Lei 14.133/2021"},
            "informacaoComplementar": "",
            "numeroCompra": "000002/2026",
            "anoCompra": 2026,
        },
    ],
    "totalRegistros": 2,
    "totalPaginas": 1,
}


@pytest.fixture
def sample_pncp_response():
    return SAMPLE_PNCP_RESPONSE
```

```python
# tests/test_pncp.py
import httpx
import respx
import pytest
from datetime import datetime, timedelta

from licitacao_auto.pncp import buscar_licitacoes, filtrar_licitacoes, _parse_licitacao
from licitacao_auto.modelos import Licitacao


PNCP_URL = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"


def test_parse_licitacao_from_api_response(sample_pncp_response):
    raw = sample_pncp_response["data"][0]
    lic = _parse_licitacao(raw)

    assert isinstance(lic, Licitacao)
    assert lic.orgao == "Prefeitura Municipal de Campinas"
    assert lic.estado == "SP"
    assert lic.valor_estimado == 25000.00
    assert lic.preferencial_me_mei is True


def test_parse_licitacao_no_me_mei(sample_pncp_response):
    raw = sample_pncp_response["data"][1]
    lic = _parse_licitacao(raw)
    assert lic.preferencial_me_mei is False


@respx.mock
@pytest.mark.asyncio
async def test_buscar_licitacoes_paginacao(sample_pncp_response):
    respx.get(PNCP_URL).mock(
        return_value=httpx.Response(200, json=sample_pncp_response)
    )

    resultado = await buscar_licitacoes(dias_busca=2)
    assert len(resultado) == 2
    assert resultado[0].orgao == "Prefeitura Municipal de Campinas"


@respx.mock
@pytest.mark.asyncio
async def test_buscar_licitacoes_retry_on_error(sample_pncp_response):
    route = respx.get(PNCP_URL)
    route.side_effect = [
        httpx.Response(500),
        httpx.Response(200, json=sample_pncp_response),
    ]

    resultado = await buscar_licitacoes(dias_busca=2)
    assert len(resultado) == 2


@respx.mock
@pytest.mark.asyncio
async def test_buscar_licitacoes_all_retries_fail():
    respx.get(PNCP_URL).mock(return_value=httpx.Response(500))

    with pytest.raises(Exception, match="PNCP"):
        await buscar_licitacoes(dias_busca=2)


def test_filtrar_por_valor():
    lics = [
        Licitacao(
            numero="1", orgao="A", valor_estimado=5000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao de material",
        ),
        Licitacao(
            numero="2", orgao="B", valor_estimado=15000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao de material",
        ),
        Licitacao(
            numero="3", orgao="C", valor_estimado=50000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao de material",
        ),
    ]
    result = filtrar_licitacoes(lics, valor_min=10000, valor_max=40000)
    assert len(result) == 1
    assert result[0].numero == "2"


def test_filtrar_por_dias_min_pregao():
    hoje = datetime.now()
    lics = [
        Licitacao(
            numero="1", orgao="A", valor_estimado=15000,
            data_pregao=hoje + timedelta(days=5),  # too soon
            link="", estado="SP", cidade="SP", objeto="Aquisicao",
        ),
        Licitacao(
            numero="2", orgao="B", valor_estimado=15000,
            data_pregao=hoje + timedelta(days=15),  # ok
            link="", estado="SP", cidade="SP", objeto="Aquisicao",
        ),
    ]
    result = filtrar_licitacoes(lics, dias_min_pregao=10)
    assert len(result) == 1
    assert result[0].numero == "2"


def test_filtrar_por_uf():
    lics = [
        Licitacao(
            numero="1", orgao="A", valor_estimado=15000, data_pregao=datetime(2026, 5, 1),
            link="", estado="SP", cidade="SP", objeto="Aquisicao",
        ),
        Licitacao(
            numero="2", orgao="B", valor_estimado=15000, data_pregao=datetime(2026, 5, 1),
            link="", estado="RJ", cidade="RJ", objeto="Aquisicao",
        ),
    ]
    result = filtrar_licitacoes(lics, uf="SP")
    assert len(result) == 1
    assert result[0].estado == "SP"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_pncp.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement PNCP client**

```python
# src/licitacao_auto/pncp.py
"""PNCP API client — fetches and filters Brazilian government procurements."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, time

import httpx

from licitacao_auto.modelos import Licitacao

PNCP_BASE = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds


def _parse_licitacao(raw: dict) -> Licitacao:
    """Parse a single PNCP API result into a Licitacao model."""
    orgao = raw.get("orgaoEntidade", {})
    dt_str = raw.get("dataEncerramentoProposta", "")
    dt = datetime.fromisoformat(dt_str) if dt_str else datetime.now()

    complementar = (raw.get("informacaoComplementar") or "").lower()
    me_mei = any(kw in complementar for kw in ["me/epp", "me/mei", "exclusivo me", "microempresa"])

    return Licitacao(
        numero=raw.get("numeroCompra", ""),
        orgao=orgao.get("razaoSocial", ""),
        valor_estimado=raw.get("valorTotalEstimado", 0.0),
        data_pregao=dt,
        hora_pregao=time(dt.hour, dt.minute) if dt_str else None,
        link=raw.get("linkSistemaOrigem", ""),
        estado=orgao.get("uf", ""),
        cidade=orgao.get("municipio", ""),
        preferencial_me_mei=me_mei,
        objeto=raw.get("objetoCompra", ""),
        itens_raw=[],
    )


async def buscar_licitacoes(
    dias_busca: int = 2,
    pagina_tamanho: int = 50,
) -> list[Licitacao]:
    """Fetch procurements from PNCP API with retry logic."""
    hoje = datetime.now()
    data_inicial = (hoje - timedelta(days=dias_busca)).strftime("%Y%m%d")
    data_final = hoje.strftime("%Y%m%d")

    licitacoes: list[Licitacao] = []
    pagina = 1

    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            params = {
                "dataInicial": data_inicial,
                "dataFinal": data_final,
                "codigoModalidadeContratacao": 6,  # pregao eletronico
                "pagina": pagina,
                "tamanhoPagina": pagina_tamanho,
            }

            response = await _request_with_retry(client, PNCP_BASE, params)
            data = response.json()

            for item in data.get("data", []):
                licitacoes.append(_parse_licitacao(item))

            total_paginas = data.get("totalPaginas", 1)
            if pagina >= total_paginas:
                break
            pagina += 1

    return licitacoes


async def _request_with_retry(
    client: httpx.AsyncClient,
    url: str,
    params: dict,
) -> httpx.Response:
    """HTTP GET with exponential backoff retry."""
    for attempt in range(MAX_RETRIES):
        response = await client.get(url, params=params)
        if response.status_code == 200:
            return response
        if attempt < MAX_RETRIES - 1:
            await asyncio.sleep(BACKOFF_BASE ** (attempt + 1))

    raise Exception(f"PNCP API falhou apos {MAX_RETRIES} tentativas (status {response.status_code})")


def filtrar_licitacoes(
    licitacoes: list[Licitacao],
    valor_min: float = 0,
    valor_max: float = float("inf"),
    itens_min: int = 1,
    dias_min_pregao: int = 0,
    uf: str | None = None,
) -> list[Licitacao]:
    """Apply client-side filters to procurement list."""
    hoje = datetime.now()
    resultado = []

    for lic in licitacoes:
        if lic.valor_estimado < valor_min or lic.valor_estimado > valor_max:
            continue
        dias_ate_pregao = (lic.data_pregao - hoje).days
        if dias_ate_pregao < dias_min_pregao:
            continue
        if uf and lic.estado.upper() != uf.upper():
            continue
        resultado.append(lic)

    return resultado
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_pncp.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/pncp.py tests/conftest.py tests/test_pncp.py
git commit -m "feat: add PNCP API client with filters and retry"
```

---

### Task 4: Item Extraction (Claude)

**Files:**
- Create: `src/licitacao_auto/extracao.py`
- Create: `tests/test_extracao.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_extracao.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime

from licitacao_auto.extracao import extrair_itens
from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao


MOCK_CLAUDE_EXTRACTION = {
    "itens": [
        {
            "item_original": "Material caneta esferografica azul cx 50",
            "item_normalizado": "Caneta esferografica azul",
            "termo_busca": "caneta esferografica azul preco atacado caixa",
            "quantidade": 500,
            "valor_unitario_estimado": 2.50,
            "valor_total_estimado": 1250.00,
        }
    ],
    "valor_total_edital": 25000.00,
    "resumo": "Aquisicao de material de escritorio",
    "categoria": "Material de Escritorio",
}


def _make_licitacao(**kwargs) -> Licitacao:
    defaults = dict(
        numero="PE 001/2026",
        orgao="Prefeitura X",
        valor_estimado=25000.00,
        data_pregao=datetime(2026, 5, 1),
        link="https://pncp.gov.br/12345",
        estado="SP",
        cidade="Campinas",
        objeto="Aquisicao de material de escritorio",
        itens_raw=[
            {"descricao": "caneta esferografica azul cx 50", "quantidade": 500, "valorUnitarioEstimado": 2.50}
        ],
    )
    defaults.update(kwargs)
    return Licitacao(**defaults)


@pytest.mark.asyncio
async def test_extrair_itens_returns_extracao():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_EXTRACTION
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    lic = _make_licitacao()
    result = await extrair_itens(lic, client=mock_client)

    assert isinstance(result, ExtracaoLicitacao)
    assert len(result.itens) == 1
    assert result.itens[0].item_normalizado == "Caneta esferografica azul"
    assert result.categoria == "Material de Escritorio"


@pytest.mark.asyncio
async def test_extrair_itens_calls_claude_with_correct_model():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_EXTRACTION
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    lic = _make_licitacao()
    await extrair_itens(lic, client=mock_client)

    call_kwargs = mock_client.messages.create.call_args.kwargs
    assert call_kwargs["model"] == "claude-haiku-4-5-20251001"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_extracao.py -v`
Expected: FAIL

- [ ] **Step 3: Implement extraction module**

```python
# src/licitacao_auto/extracao.py
"""Claude-powered item extraction and normalization."""

from __future__ import annotations

import json

from anthropic import AsyncAnthropic

from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao

MODEL = "claude-haiku-4-5-20251001"

EXTRACTION_TOOL = {
    "name": "registrar_extracao",
    "description": "Registra os itens extraidos e normalizados de uma licitacao.",
    "input_schema": {
        "type": "object",
        "properties": {
            "itens": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_original": {"type": "string"},
                        "item_normalizado": {"type": "string"},
                        "termo_busca": {"type": "string"},
                        "quantidade": {"type": "integer"},
                        "valor_unitario_estimado": {"type": "number"},
                        "valor_total_estimado": {"type": "number"},
                    },
                    "required": [
                        "item_original", "item_normalizado", "termo_busca",
                        "quantidade", "valor_unitario_estimado", "valor_total_estimado",
                    ],
                },
            },
            "valor_total_edital": {"type": "number"},
            "resumo": {"type": "string"},
            "categoria": {"type": "string"},
        },
        "required": ["itens", "valor_total_edital", "resumo", "categoria"],
    },
}

SYSTEM_PROMPT = """Voce eh um especialista em licitacoes brasileiras.
Receba os dados de uma licitacao e extraia os itens.

Para cada item:
- Normalize o nome (remova codigos, abreviacoes desnecessarias)
- Gere um termo de busca otimizado para encontrar o preco de mercado (inclua "preco atacado" ou "preco unitario")
- Normalize unidades (ex: "Caixa 50un por R$60" deve virar valor unitario R$1,20)
- Mantenha quantidades e valores estimados

Classifique a categoria geral dos produtos (ex: Material de Escritorio, Eletronicos, Informatica, etc.)
Gere um resumo curto do objeto da licitacao."""


async def extrair_itens(
    licitacao: Licitacao,
    client: AsyncAnthropic | None = None,
) -> ExtracaoLicitacao:
    """Extract and normalize items from a procurement using Claude."""
    if client is None:
        client = AsyncAnthropic()

    user_msg = json.dumps(
        {
            "objeto": licitacao.objeto,
            "valor_estimado": licitacao.valor_estimado,
            "itens": licitacao.itens_raw,
        },
        ensure_ascii=False,
    )

    response = await client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[EXTRACTION_TOOL],
        tool_choice={"type": "tool", "name": "registrar_extracao"},
        messages=[{"role": "user", "content": user_msg}],
    )

    tool_result = response.content[0].input
    return ExtracaoLicitacao(**tool_result)
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_extracao.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/extracao.py tests/test_extracao.py
git commit -m "feat: add Claude-based item extraction module"
```

---

### Task 5: Price Search (Brave Search)

**Files:**
- Create: `src/licitacao_auto/pesquisa.py`
- Create: `tests/test_pesquisa.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_pesquisa.py
import json
import os
import pytest
import httpx
import respx
from pathlib import Path

from licitacao_auto.pesquisa import buscar_preco, buscar_precos_batch
from licitacao_auto.modelos import ResultadoBusca

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"

MOCK_BRAVE_RESPONSE = {
    "web": {
        "results": [
            {
                "title": "Caneta BIC Cristal Azul - Caixa 50un",
                "description": "R$ 59,90 a caixa com 50 unidades. Frete gratis.",
                "url": "https://www.mercadolivre.com.br/caneta-bic",
            },
            {
                "title": "Caneta esferografica azul atacado",
                "description": "A partir de R$ 0,89 unidade. Compre 100+ com desconto.",
                "url": "https://www.kalunga.com.br/caneta",
            },
        ]
    }
}


@respx.mock
@pytest.mark.asyncio
async def test_buscar_preco_retorna_resultado():
    respx.get(BRAVE_URL).mock(
        return_value=httpx.Response(200, json=MOCK_BRAVE_RESPONSE)
    )

    result = await buscar_preco("caneta esferografica azul preco atacado", api_key="test-key")

    assert isinstance(result, ResultadoBusca)
    assert len(result.resultados) == 2
    assert "Caneta BIC" in result.resultados[0]["titulo"]


@respx.mock
@pytest.mark.asyncio
async def test_buscar_preco_sem_resultados():
    respx.get(BRAVE_URL).mock(
        return_value=httpx.Response(200, json={"web": {"results": []}})
    )

    result = await buscar_preco("produto inexistente xyz123", api_key="test-key")
    assert len(result.resultados) == 0


@respx.mock
@pytest.mark.asyncio
async def test_buscar_precos_batch_respeita_limite():
    respx.get(BRAVE_URL).mock(
        return_value=httpx.Response(200, json=MOCK_BRAVE_RESPONSE)
    )

    termos = ["termo1", "termo2", "termo3"]
    results = await buscar_precos_batch(termos, api_key="test-key", max_buscas=2)

    # Should only search 2 of 3 terms
    assert len(results) == 2


def test_cache_salva_e_recupera(tmp_path):
    from licitacao_auto.pesquisa import _cache_path, _save_cache, _load_cache

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()

    resultado = ResultadoBusca(
        termo="caneta azul",
        resultados=[{"titulo": "Caneta", "snippet": "R$1", "url": "https://x.com"}],
    )

    _save_cache(resultado, cache_dir=cache_dir)
    loaded = _load_cache("caneta azul", cache_dir=cache_dir)

    assert loaded is not None
    assert loaded.termo == "caneta azul"
    assert len(loaded.resultados) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_pesquisa.py -v`
Expected: FAIL

- [ ] **Step 3: Implement search module**

```python
# src/licitacao_auto/pesquisa.py
"""Brave Search API client for market price lookup."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import date
from pathlib import Path

import httpx

from licitacao_auto.modelos import ResultadoBusca

BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
DEFAULT_CACHE_DIR = Path("cache")


def _cache_path(termo: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> Path:
    """Generate cache file path for a search term."""
    hoje = date.today().isoformat()
    term_hash = hashlib.md5(termo.encode()).hexdigest()[:12]
    return cache_dir / f"{hoje}_{term_hash}.json"


def _save_cache(resultado: ResultadoBusca, cache_dir: Path = DEFAULT_CACHE_DIR) -> None:
    """Save search result to cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = _cache_path(resultado.termo, cache_dir)
    path.write_text(resultado.model_dump_json(), encoding="utf-8")


def _load_cache(termo: str, cache_dir: Path = DEFAULT_CACHE_DIR) -> ResultadoBusca | None:
    """Load cached search result if available."""
    path = _cache_path(termo, cache_dir)
    if path.exists():
        return ResultadoBusca.model_validate_json(path.read_text(encoding="utf-8"))
    return None


async def buscar_preco(
    termo: str,
    api_key: str,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> ResultadoBusca:
    """Search Brave for market price of an item."""
    cached = _load_cache(termo, cache_dir)
    if cached:
        return cached

    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            BRAVE_URL,
            params={"q": termo, "count": 5},
            headers={"X-Subscription-Token": api_key, "Accept": "application/json"},
        )
        response.raise_for_status()

    data = response.json()
    raw_results = data.get("web", {}).get("results", [])

    resultado = ResultadoBusca(
        termo=termo,
        resultados=[
            {
                "titulo": r.get("title", ""),
                "snippet": r.get("description", ""),
                "url": r.get("url", ""),
            }
            for r in raw_results
        ],
    )

    _save_cache(resultado, cache_dir)
    return resultado


async def buscar_precos_batch(
    termos: list[str],
    api_key: str,
    max_buscas: int = 200,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> list[ResultadoBusca]:
    """Search prices for multiple terms with rate limiting."""
    resultados = []

    for i, termo in enumerate(termos):
        if i >= max_buscas:
            break
        resultado = await buscar_preco(termo, api_key, cache_dir)
        resultados.append(resultado)
        if i < len(termos) - 1 and i < max_buscas - 1:
            await asyncio.sleep(1)  # rate limiting

    return resultados
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_pesquisa.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/pesquisa.py tests/test_pesquisa.py
git commit -m "feat: add Brave Search price lookup with cache"
```

---

### Task 6: Margin Evaluation (Claude)

**Files:**
- Create: `src/licitacao_auto/avaliacao.py`
- Create: `tests/test_avaliacao.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_avaliacao.py
import pytest
from unittest.mock import AsyncMock, MagicMock

from licitacao_auto.avaliacao import avaliar_margem
from licitacao_auto.modelos import ExtracaoLicitacao, ItemExtraido, ResultadoBusca, AvaliacaoLicitacao


MOCK_CLAUDE_AVALIACAO = {
    "itens": [
        {
            "item": "Caneta esferografica azul",
            "valor_edital_unitario": 2.50,
            "preco_mercado_estimado": 1.20,
            "fonte_preco": "Mercado Livre - Caixa 50un por R$60",
            "margem_unitaria_pct": 52.0,
            "confianca_preco": "alta",
        }
    ],
    "valor_total_edital": 25000.00,
    "custo_total_estimado": 14000.00,
    "margem_total_pct": 44.0,
    "classificacao": "viavel",
    "justificativa": "Margem ponderada de 44%. Todos os itens com margem positiva.",
}


def _make_extracao() -> ExtracaoLicitacao:
    return ExtracaoLicitacao(
        itens=[
            ItemExtraido(
                item_original="caneta azul cx 50",
                item_normalizado="Caneta esferografica azul",
                termo_busca="caneta esferografica azul preco atacado",
                quantidade=500,
                valor_unitario_estimado=2.50,
                valor_total_estimado=1250.00,
            )
        ],
        valor_total_edital=25000.00,
        resumo="Material de escritorio",
        categoria="Material de Escritorio",
    )


def _make_resultados_busca() -> list[ResultadoBusca]:
    return [
        ResultadoBusca(
            termo="caneta esferografica azul preco atacado",
            resultados=[
                {"titulo": "Caneta BIC Caixa 50", "snippet": "R$ 59,90", "url": "https://ml.com/123"},
            ],
        )
    ]


@pytest.mark.asyncio
async def test_avaliar_margem_retorna_avaliacao():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_AVALIACAO
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    extracao = _make_extracao()
    busca = _make_resultados_busca()

    result = await avaliar_margem(extracao, busca, client=mock_client)

    assert isinstance(result, AvaliacaoLicitacao)
    assert result.classificacao == "viavel"
    assert result.margem_total_pct == 44.0
    assert len(result.itens) == 1


@pytest.mark.asyncio
async def test_avaliar_margem_usa_haiku():
    mock_client = AsyncMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock()]
    mock_response.content[0].input = MOCK_CLAUDE_AVALIACAO
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    await avaliar_margem(_make_extracao(), _make_resultados_busca(), client=mock_client)

    call_kwargs = mock_client.messages.create.call_args.kwargs
    assert call_kwargs["model"] == "claude-haiku-4-5-20251001"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_avaliacao.py -v`
Expected: FAIL

- [ ] **Step 3: Implement evaluation module**

```python
# src/licitacao_auto/avaliacao.py
"""Claude-powered margin evaluation."""

from __future__ import annotations

import json

from anthropic import AsyncAnthropic

from licitacao_auto.modelos import ExtracaoLicitacao, ResultadoBusca, AvaliacaoLicitacao

MODEL = "claude-haiku-4-5-20251001"

EVALUATION_TOOL = {
    "name": "registrar_avaliacao",
    "description": "Registra a avaliacao de margem de lucro de uma licitacao.",
    "input_schema": {
        "type": "object",
        "properties": {
            "itens": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "item": {"type": "string"},
                        "valor_edital_unitario": {"type": "number"},
                        "preco_mercado_estimado": {"type": "number"},
                        "fonte_preco": {"type": "string"},
                        "margem_unitaria_pct": {"type": "number"},
                        "confianca_preco": {
                            "type": "string",
                            "enum": ["alta", "media", "baixa", "sem_dados"],
                        },
                    },
                    "required": [
                        "item", "valor_edital_unitario", "preco_mercado_estimado",
                        "fonte_preco", "margem_unitaria_pct", "confianca_preco",
                    ],
                },
            },
            "valor_total_edital": {"type": "number"},
            "custo_total_estimado": {"type": "number"},
            "margem_total_pct": {"type": "number"},
            "classificacao": {"type": "string", "enum": ["viavel", "marginal", "inviavel"]},
            "justificativa": {"type": "string"},
        },
        "required": [
            "itens", "valor_total_edital", "custo_total_estimado",
            "margem_total_pct", "classificacao", "justificativa",
        ],
    },
}

SYSTEM_PROMPT = """Voce eh um analista de viabilidade de licitacoes brasileiras.

Receba os itens extraidos de uma licitacao e os resultados de pesquisa de precos de mercado.

Para cada item:
- Interprete os precos encontrados nos resultados de busca
- Normalize para valor unitario (ex: "Caixa 50un por R$60" = R$1,20/un)
- Calcule a margem: (valor_edital - preco_mercado) / valor_edital * 100
- Avalie a confianca do preco encontrado (alta/media/baixa/sem_dados)

Calcule a margem ponderada TOTAL (considerando quantidade x valor de cada item).
A margem total eh o que importa, nao a margem individual.

Classificacao:
- "viavel": margem total >= 10%
- "marginal": margem total entre 5% e 10%
- "inviavel": margem total < 5%

Justifique a classificacao em 1-2 frases."""


async def avaliar_margem(
    extracao: ExtracaoLicitacao,
    resultados_busca: list[ResultadoBusca],
    client: AsyncAnthropic | None = None,
) -> AvaliacaoLicitacao:
    """Evaluate profit margin for a procurement using Claude."""
    if client is None:
        client = AsyncAnthropic()

    busca_por_termo = {r.termo: r.resultados for r in resultados_busca}

    itens_com_busca = []
    for item in extracao.itens:
        itens_com_busca.append({
            "item": item.item_normalizado,
            "valor_unitario_edital": item.valor_unitario_estimado,
            "valor_total_edital": item.valor_total_estimado,
            "quantidade": item.quantidade,
            "resultados_busca": busca_por_termo.get(item.termo_busca, []),
        })

    user_msg = json.dumps(
        {
            "valor_total_edital": extracao.valor_total_edital,
            "itens": itens_com_busca,
        },
        ensure_ascii=False,
    )

    response = await client.messages.create(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[EVALUATION_TOOL],
        tool_choice={"type": "tool", "name": "registrar_avaliacao"},
        messages=[{"role": "user", "content": user_msg}],
    )

    tool_result = response.content[0].input
    return AvaliacaoLicitacao(**tool_result)
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_avaliacao.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/avaliacao.py tests/test_avaliacao.py
git commit -m "feat: add Claude-based margin evaluation module"
```

---

### Task 7: Excel Output (JVB Format)

**Files:**
- Create: `src/licitacao_auto/excel.py`
- Create: `tests/test_excel.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_excel.py
import pytest
from datetime import datetime, time
from pathlib import Path
import openpyxl

from licitacao_auto.excel import gerar_planilha
from licitacao_auto.modelos import (
    Licitacao, ExtracaoLicitacao, ItemExtraido,
    AvaliacaoLicitacao, ItemAvaliado,
)


def _make_pipeline_result():
    """Create a complete pipeline result for one procurement."""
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
    return licitacao, extracao, avaliacao


def test_gerar_planilha_cria_arquivo(tmp_path):
    lic, ext, aval = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval)],
        output_dir=tmp_path,
        template_path=None,  # without template for test
    )

    assert output_path.exists()
    assert output_path.suffix == ".xlsx"


def test_gerar_planilha_cabecalho_na_linha_12(tmp_path):
    lic, ext, aval = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval)],
        output_dir=tmp_path,
        template_path=None,
    )

    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    # Header should be on row 12
    assert ws.cell(row=12, column=2).value == "#"
    assert ws.cell(row=12, column=3).value == "Descrição"
    assert ws.cell(row=12, column=6).value == "Valor Indicado"


def test_gerar_planilha_dados_na_linha_13(tmp_path):
    lic, ext, aval = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval)],
        output_dir=tmp_path,
        template_path=None,
    )

    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    # Data starts at row 13
    assert ws.cell(row=13, column=2).value == 1  # #
    assert ws.cell(row=13, column=6).value == 25000.00  # Valor
    assert ws.cell(row=13, column=10).value == "Prefeitura de Campinas"  # Orgao
    assert ws.cell(row=13, column=11).value == "SP"  # Estado


def test_gerar_planilha_formulas_margem(tmp_path):
    lic, ext, aval = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval)],
        output_dir=tmp_path,
        template_path=None,
    )

    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    # Gross Margin R$ = F13 - P13
    assert ws.cell(row=13, column=18).value == "=F13-P13"
    # Gross Margin % = R13/F13
    assert ws.cell(row=13, column=19).value == "=R13/F13"


def test_gerar_planilha_preco_internet(tmp_path):
    lic, ext, aval = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval)],
        output_dir=tmp_path,
        template_path=None,
    )

    wb = openpyxl.load_workbook(output_path)
    ws = wb.active
    # col P (16) = custo estimado
    assert ws.cell(row=13, column=16).value == 14000.00


def test_gerar_planilha_com_template(tmp_path):
    # Create a minimal template
    template_path = tmp_path / "template.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Controle Tabela - UTILIZAR ESTE"
    ws.cell(row=2, column=4, value="LEGENDA")
    ws.cell(row=3, column=4, value="Quazy")
    wb.save(template_path)

    lic, ext, aval = _make_pipeline_result()
    output_path = gerar_planilha(
        resultados=[(lic, ext, aval)],
        output_dir=tmp_path,
        template_path=template_path,
    )

    wb = openpyxl.load_workbook(output_path)
    ws = wb["Controle Tabela - UTILIZAR ESTE"]
    # Legend preserved
    assert ws.cell(row=2, column=4).value == "LEGENDA"
    # Data filled
    assert ws.cell(row=13, column=6).value == 25000.00
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_excel.py -v`
Expected: FAIL

- [ ] **Step 3: Implement Excel module**

```python
# src/licitacao_auto/excel.py
"""Excel output in JVB operational format."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import openpyxl

from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao

# Column mapping (1-indexed): matches JVB template
COL = {
    "num": 2,           # B: #
    "descricao": 3,     # C: Descrição
    "categoria": 4,     # D: Categoria de Produtos
    "tipo": 5,          # E: Tipo de Licitação
    "valor": 6,         # F: Valor Indicado
    "data_limite": 7,   # G: Data limite
    "hora": 8,          # H: Hora
    "edital": 9,        # I: Edital Nº
    "orgao": 10,        # J: Orgão
    "estado": 11,       # K: Estado
    "cidade": 12,       # L: Cidade
    "link": 13,         # M: Link da Licitação
    "me_mei": 14,       # N: Preferencial ME ou MEI
    "docs": 15,         # O: Documentos da Licitação
    "preco_internet": 16,  # P: Preço total do produto na internet
    "link_produto": 17,    # Q: Link do Produto
    "margin_rs": 18,       # R: Gross Margin R$
    "margin_pct": 19,      # S: Gross Margin%
    "obs": 20,             # T: Observações/Comentários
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


PipelineResult = tuple[Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao]


def gerar_planilha(
    resultados: list[PipelineResult],
    output_dir: Path,
    template_path: Path | None = None,
) -> Path:
    """Generate Excel workbook in JVB format."""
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
        # Write headers
        for col, header in HEADERS.items():
            ws.cell(row=HEADER_ROW, column=col, value=header)

    # Sort by margin (highest first)
    resultados_sorted = sorted(
        resultados, key=lambda r: r[2].margem_total_pct, reverse=True
    )

    for i, (lic, ext, aval) in enumerate(resultados_sorted):
        row = DATA_START_ROW + i

        # Phase 1: Triage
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

        # Phase 2: Pricing
        ws.cell(row=row, column=COL["preco_internet"], value=aval.custo_total_estimado)

        # Best source link
        if aval.itens:
            ws.cell(row=row, column=COL["link_produto"], value=aval.itens[0].fonte_preco)

        # Margin formulas
        ws.cell(row=row, column=COL["margin_rs"], value=f"=F{row}-P{row}")
        ws.cell(row=row, column=COL["margin_pct"], value=f"=R{row}/F{row}")

        # Phase 3: Observations
        classificacao_emoji = {"viavel": "VIAVEL", "marginal": "MARGINAL", "inviavel": "INVIAVEL"}
        obs = f"[{classificacao_emoji.get(aval.classificacao, aval.classificacao)}] {aval.justificativa}"
        ws.cell(row=row, column=COL["obs"], value=obs)

    wb.save(output_path)
    return output_path
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_excel.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/excel.py tests/test_excel.py
git commit -m "feat: add Excel output in JVB operational format"
```

---

### Task 8: CLI Entry Point

**Files:**
- Create: `src/licitacao_auto/cli.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_cli.py
import pytest
from typer.testing import CliRunner
from unittest.mock import patch, AsyncMock

from licitacao_auto.cli import app

runner = CliRunner()


def test_cli_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "valor-min" in result.stdout
    assert "valor-max" in result.stdout


def test_cli_buscar_help():
    result = runner.invoke(app, ["buscar", "--help"])
    assert result.exit_code == 0
    assert "dias-busca" in result.stdout
    assert "dias-min-pregao" in result.stdout
    assert "uf" in result.stdout
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_cli.py -v`
Expected: FAIL

- [ ] **Step 3: Implement CLI**

```python
# src/licitacao_auto/cli.py
"""CLI entry point — orchestrates the full pipeline."""

from __future__ import annotations

import asyncio
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from licitacao_auto.modelos import Licitacao, ExtracaoLicitacao, AvaliacaoLicitacao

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
    """Full pipeline: collect → extract → search → evaluate → excel."""
    import os
    from anthropic import AsyncAnthropic
    from licitacao_auto.pncp import buscar_licitacoes, filtrar_licitacoes
    from licitacao_auto.extracao import extrair_itens
    from licitacao_auto.pesquisa import buscar_precos_batch
    from licitacao_auto.avaliacao import avaliar_margem
    from licitacao_auto.excel import gerar_planilha

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        # Step 1: Collect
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
        progress.update(task, description=f"Encontradas {len(licitacoes)} licitacoes apos filtros")

        if not licitacoes:
            console.print("[yellow]Nenhuma licitacao encontrada com os filtros informados.[/yellow]")
            return

        # Step 2: Extract items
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

            # Step 3: Search prices
            termos = [item.termo_busca for item in extracao.itens]
            progress.update(
                task,
                description=f"Pesquisando precos ({len(termos)} itens) - licitacao {i+1}/{len(licitacoes)}",
            )
            busca = await buscar_precos_batch(termos, api_key=brave_key, max_buscas=max_buscas)

            # Step 4: Evaluate margin
            progress.update(task, description=f"Avaliando margem - licitacao {i+1}/{len(licitacoes)}")
            try:
                avaliacao = await avaliar_margem(extracao, busca, client=claude_client)
            except Exception as e:
                console.print(f"[red]Erro ao avaliar margem de {lic.numero}: {e}[/red]")
                continue

            resultados.append((lic, extracao, avaliacao))

        if not resultados:
            console.print("[yellow]Nenhuma licitacao processada com sucesso.[/yellow]")
            return

        # Step 5: Generate Excel
        progress.update(task, description="Gerando planilha...")
        output_path = gerar_planilha(
            resultados=resultados,
            output_dir=output_dir,
            template_path=template,
        )

    # Summary
    viaveis = sum(1 for _, _, a in resultados if a.classificacao == "viavel")
    marginais = sum(1 for _, _, a in resultados if a.classificacao == "marginal")
    inviaveis = sum(1 for _, _, a in resultados if a.classificacao == "inviavel")

    console.print(f"\n[bold green]Planilha gerada:[/bold green] {output_path}")
    console.print(f"  Viaveis: {viaveis} | Marginais: {marginais} | Inviaveis: {inviaveis}")
    console.print(f"  Total processadas: {len(resultados)}/{len(licitacoes)}")
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_cli.py -v`
Expected: All PASS

- [ ] **Step 5: Commit**

```bash
git add src/licitacao_auto/cli.py tests/test_cli.py
git commit -m "feat: add CLI entry point with full pipeline orchestration"
```

---

### Task 9: Integration Test + API Keys

**Files:**
- Create: `tests/test_integration.py`
- Modify: `.env` (user creates from `.env.example`)

- [ ] **Step 1: Write integration test (skipped without API keys)**

```python
# tests/test_integration.py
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
```

- [ ] **Step 2: Run unit tests (all should pass)**

Run: `pytest tests/ -v --ignore=tests/test_integration.py`
Expected: All PASS

- [ ] **Step 3: User creates .env with real keys**

```bash
cp .env.example .env
# Edit .env with real API keys
```

- [ ] **Step 4: Run integration test**

Run: `pytest tests/test_integration.py -v`
Expected: PASS (with real API keys)

- [ ] **Step 5: Commit test file**

```bash
git add tests/test_integration.py
git commit -m "feat: add integration test for full pipeline"
```

---

## Execution Order

Tasks must be executed in order (each depends on the previous):

1. **Task 1** → Project scaffolding (no dependencies)
2. **Task 2** → Models (needed by all other modules)
3. **Task 3** → PNCP client (needs models)
4. **Task 4** → Extraction (needs models)
5. **Task 5** → Price search (needs models)
6. **Task 6** → Margin evaluation (needs models + extraction + search models)
7. **Task 7** → Excel output (needs all models)
8. **Task 8** → CLI (needs all modules)
9. **Task 9** → Integration test + API keys (needs everything)

Tasks 3-6 depend only on Task 2 and could be parallelized, but sequential is simpler for a solo developer.
