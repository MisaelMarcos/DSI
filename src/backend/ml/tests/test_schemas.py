"""Validacao das entradas da API (casos validos e invalidos), sem precisar do FastAPI."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from conftest import features_exemplo, observacoes_exemplo_json
from schemas import (
    NOMES_FEATURES,
    PrevisaoFeaturesRequest,
    PrevisaoLoteRequest,
    PrevisaoObservacoesRequest,
    SimulacaoRequest,
)


def test_features_validas():
    req = PrevisaoFeaturesRequest(features=features_exemplo())
    assert list(req.features.model_dump()) == NOMES_FEATURES


def test_feature_ausente():
    feats = features_exemplo()
    del feats["pressao_mb"]
    with pytest.raises(ValidationError, match="pressao_mb"):
        PrevisaoFeaturesRequest(features=feats)


def test_feature_desconhecida():
    with pytest.raises(ValidationError, match="vento_vel_ms"):
        PrevisaoFeaturesRequest(features={**features_exemplo(), "vento_vel_ms": 3.0})


@pytest.mark.parametrize(
    "campo, valor",
    [
        ("umid_pct", 130.0),
        ("chuva_1h", -1.0),
        ("pressao_mb", 0.0),
        ("hora_sin", 1.5),
        ("estacao_chuvosa", 2),
        ("temp_c", float("nan")),
        ("temp_c", "quente"),
    ],
)
def test_feature_fora_da_faixa_ou_tipo(campo, valor):
    with pytest.raises(ValidationError):
        PrevisaoFeaturesRequest(features={**features_exemplo(), campo: valor})


def test_seno_cosseno_inconsistentes():
    with pytest.raises(ValidationError, match="hora_sin"):
        PrevisaoFeaturesRequest(features={**features_exemplo(), "hora_sin": 0.9, "hora_cos": 0.9})


def test_estacao_chuvosa_nao_confere_com_mes():
    feats = features_exemplo()  # novembro -> estacao_chuvosa = 0
    with pytest.raises(ValidationError, match="estacao_chuvosa"):
        PrevisaoFeaturesRequest(features={**feats, "estacao_chuvosa": 1})


def test_orvalho_depressao_inconsistente():
    with pytest.raises(ValidationError, match="orvalho_depressao"):
        PrevisaoFeaturesRequest(features={**features_exemplo(), "orvalho_depressao": 9.0})


def test_acumulados_incoerentes():
    with pytest.raises(ValidationError, match="acumulados"):
        PrevisaoFeaturesRequest(features={**features_exemplo(), "chuva_24h": 0.0, "chuva_12h": 5.0, "chuva_6h": 1.0})


def test_lote_vazio_e_grande_demais():
    with pytest.raises(ValidationError):
        PrevisaoLoteRequest(itens=[])
    with pytest.raises(ValidationError):
        PrevisaoLoteRequest(itens=[features_exemplo()] * 501)


def test_observacoes_validas():
    req = PrevisaoObservacoesRequest(observacoes=observacoes_exemplo_json())
    assert len(req.observacoes) == 32


def test_observacoes_insuficientes():
    with pytest.raises(ValidationError, match="25"):
        PrevisaoObservacoesRequest(observacoes=observacoes_exemplo_json()[-24:])


def test_observacoes_com_lacuna():
    obs = observacoes_exemplo_json()
    del obs[-3]
    with pytest.raises(ValidationError, match="horas seguidas"):
        PrevisaoObservacoesRequest(observacoes=obs)


def test_observacoes_repetidas():
    obs = observacoes_exemplo_json()
    obs.append(dict(obs[-1]))
    with pytest.raises(ValidationError, match="repetidos"):
        PrevisaoObservacoesRequest(observacoes=obs)


@pytest.mark.parametrize(
    "alteracao, trecho",
    [
        ({"datetime": "2021-11-12T03:30:00+00:00"}, "hora cheia"),
        ({"datetime": "2021-11-12T03:00:00"}, "timezone"),
        ({"umid_pct": 101}, "umid_pct"),
        ({"temp_max_c": 20.0, "temp_min_c": 25.0}, "temp_max_c"),
        ({"chuva": 1.0}, "chuva"),
    ],
)
def test_observacao_invalida(alteracao, trecho):
    obs = observacoes_exemplo_json()
    obs[-1] = {**obs[-1], **alteracao}
    with pytest.raises(ValidationError, match=trecho):
        PrevisaoObservacoesRequest(observacoes=obs)


def test_sensor_sem_leitura_e_aceito_como_nulo():
    obs = observacoes_exemplo_json()
    obs[-2] = {**obs[-2], "pressao_mb": None, "precip_mm": None}
    PrevisaoObservacoesRequest(observacoes=obs)


def test_cenario_invalido():
    with pytest.raises(ValidationError):
        SimulacaoRequest(cenario="tempestade")
    assert SimulacaoRequest().cenario == "real"


def test_faixas_conferem_com_media_do_treino():
    from inferencia import carregar_modelo
    from schemas import FEATURES_SPEC

    modelo = carregar_modelo()
    assert [s[0] for s in FEATURES_SPEC] == modelo.features
    for nome, _, _, minimo, maximo in FEATURES_SPEC:
        media = modelo.media_feature(nome)
        assert minimo <= media <= maximo or math.isclose(media, minimo), nome
