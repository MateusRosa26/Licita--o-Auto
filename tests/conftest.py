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
