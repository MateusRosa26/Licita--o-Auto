import pytest
from typer.testing import CliRunner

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
