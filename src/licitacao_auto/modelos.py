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
    numero_controle_pncp: str = ""
    cnpj: str = ""
    ano_compra: int = 0
    sequencial_compra: int = 0
    link_sistema_origem: str = ""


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
