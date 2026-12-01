"""Modelo final: carga congelada, paridade com o PSI3 e regra de decisao."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from conftest import FIXTURES
from inferencia import MODELO_PATH, ErroHistorico, carregar_modelo


@pytest.fixture(scope="module")
def modelo():
    return carregar_modelo()


def test_modelo_carrega_com_hash_e_calibracao(modelo):
    assert modelo.versao == "1.0.0"
    assert len(modelo.features) == 33
    assert modelo.classes == ["Sem chuva", "Fraca", "Moderada", "Forte"]
    assert modelo.alertas["forte"]["limiar"] == 0.28
    assert modelo.alertas["moderada_ou_forte"]["limiar"] == 0.49
    assert modelo.calibracao is not None


def test_modelo_alterado_e_recusado(tmp_path):
    dados = json.loads(MODELO_PATH.read_text(encoding="utf-8"))
    dados["alertas"]["forte"]["limiar"] = 0.01
    adulterado = tmp_path / "modelo_chuva.json"
    adulterado.write_text(json.dumps(dados), encoding="utf-8")
    with pytest.raises(ValueError, match="hash"):
        carregar_modelo(adulterado, caminho_calibracao=None)


def test_reproduz_exemplo_oficial_do_psi3(modelo, obs_exemplo):
    esperado = json.loads((FIXTURES / "exemplo_saida_psi3.json").read_text(encoding="utf-8"))
    r = modelo.prever_de_observacoes(obs_exemplo)
    rotulos = {"sem_chuva": "Sem chuva", "fraca": "Fraca", "moderada": "Moderada", "forte": "Forte"}
    for chave, rotulo in rotulos.items():
        assert r["probabilidades"][chave] == pytest.approx(esperado["probabilidades"][rotulo], abs=1e-4)
    assert r["classe_mais_provavel"] == esperado["classe_mais_provavel"]
    assert r["nivel"] == esperado["nivel"]
    assert r["mensagem"] == esperado["mensagem"]
    assert r["alertas"]["chuva_forte"]["ativo"] is esperado["alerta_chuva_forte"]
    assert r["alertas"]["chuva_moderada_ou_forte"]["ativo"] is esperado["alerta_chuva_moderada_ou_forte"]
    assert r["referencia_utc"].startswith("2021-11-12T03:00:00")
    assert r["avisos"] == []


def test_probabilidades_somam_um(modelo, obs_exemplo):
    r = modelo.prever_de_observacoes(obs_exemplo)
    assert sum(r["probabilidades"].values()) == pytest.approx(1.0, abs=1e-3)
    assert r["prob_chuva"] == pytest.approx(1 - r["probabilidades"]["sem_chuva"], abs=1e-4)


@pytest.mark.parametrize(
    "proba, nivel, nivel_chuva",
    [
        ([0.70, 0.25, 0.04, 0.01], "sem_alerta", "sem_alerta"),
        ([0.20, 0.30, 0.30, 0.20], "atencao_chuva_moderada_ou_forte", "monitoramento"),
        ([0.30, 0.22, 0.29, 0.19], "sem_alerta", "sem_alerta"),  # 0,48 < 0,49
        ([0.20, 0.32, 0.20, 0.28], "alerta_chuva_forte", "alerta"),  # 0,28 exato
        ([0.10, 0.62, 0.01, 0.27], "sem_alerta", "sem_alerta"),
    ],
)
def test_regra_de_decisao_nos_limiares(modelo, proba, nivel, nivel_chuva):
    d = modelo.decidir(np.array(proba))
    assert d["nivel"] == nivel
    assert d["nivel_chuva"] == nivel_chuva


def test_chances_calibradas_sao_menores_e_monotonas(modelo):
    baixo = modelo.decidir(np.array([0.70, 0.25, 0.04, 0.01]))["chances_estimadas"]
    alto = modelo.decidir(np.array([0.03, 0.12, 0.30, 0.55]))["chances_estimadas"]
    assert baixo["forte"] <= alto["forte"]
    assert baixo["chuva"] <= alto["chuva"]
    assert alto["forte"] < 0.55  # score bruto e inflado pelo class_weight


def test_amplitude_ausente_usa_media_do_treino(modelo, obs_exemplo):
    sem_extremos = obs_exemplo.drop(columns=[c for c in obs_exemplo.columns if c.endswith(("_max_mb", "_min_mb", "_max_c", "_min_c", "_max_pct", "_min_pct"))])
    r = modelo.prever_de_observacoes(sem_extremos)
    assert r["features"]["amp_pressao_1h"] == pytest.approx(modelo.media_feature("amp_pressao_1h"), abs=1e-6)
    assert len(r["avisos"]) == 3


def test_lacuna_no_historico_e_recusada(modelo, obs_exemplo):
    with pytest.raises(ErroHistorico, match="25 horas seguidas"):
        modelo.prever_de_observacoes(obs_exemplo.drop(index=obs_exemplo.index[-5]))


def test_historico_curto_e_recusado(modelo, obs_exemplo):
    with pytest.raises(ErroHistorico):
        modelo.prever_de_observacoes(obs_exemplo.tail(20))


def test_leitura_fora_da_faixa_vira_ausente(modelo, obs_exemplo):
    df = obs_exemplo.copy()
    df.loc[df.index[-1], "pressao_mb"] = "0"  # sensor zerado
    r = modelo.prever_de_observacoes(df)
    assert any("pressao_mb" in a for a in r["avisos"])
    assert 950 <= r["observacao"]["pressao_mb"] <= 1050  # forward-fill da hora anterior


def test_prever_features_igual_a_observacoes(modelo, obs_exemplo):
    via_obs = modelo.prever_de_observacoes(obs_exemplo)
    via_feats = modelo.prever_features(via_obs["features"])
    assert via_feats["probabilidades"] == via_obs["probabilidades"]


def test_features_com_nan_sao_recusadas(modelo, obs_exemplo):
    feats = modelo.prever_de_observacoes(obs_exemplo)["features"]
    feats["umid_pct"] = float("nan")
    with pytest.raises(ValueError):
        modelo.prever_proba(pd.DataFrame([feats]))
