"""Configuracao comum dos testes do modulo de ML."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

ML_DIR = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

# Observacoes reais da estacao A301 (PSI3, df_recife_datetime.csv) de
# 2021-11-10 20:00 a 2021-11-12 03:00 UTC: a ultima hora e a de
# PSI3/ml/classification/modelo_final/exemplo_saida.json.
CSV_EXEMPLO = FIXTURES / "observacoes_2021-11-12.csv"


@pytest.fixture
def obs_exemplo() -> pd.DataFrame:
    return pd.read_csv(CSV_EXEMPLO, dtype=str)


@pytest.fixture
def live_csv(tmp_path) -> Path:
    destino = tmp_path / "observacoes_inmet_a301.csv"
    shutil.copy(CSV_EXEMPLO, destino)
    return destino


def features_exemplo() -> dict:
    """As 33 features da hora do exemplo (vetor valido para POST /prever)."""
    from inferencia import carregar_modelo

    modelo = carregar_modelo()
    _, linha, _ = modelo.features_da_ultima_hora(pd.read_csv(CSV_EXEMPLO, dtype=str))
    feats = {nome: float(linha[nome]) for nome in modelo.features}
    feats["estacao_chuvosa"] = int(feats["estacao_chuvosa"])
    return feats


def observacoes_exemplo_json() -> list[dict]:
    """As observacoes do exemplo no formato do corpo de POST /prever/observacoes."""
    df = pd.read_csv(CSV_EXEMPLO)
    registros = []
    for linha in df.to_dict(orient="records"):
        registros.append({k: (None if pd.isna(v) else v) for k, v in linha.items()})
    return registros
