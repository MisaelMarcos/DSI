"""Requisicoes HTTP de teste contra a API (FastAPI TestClient, sem rede).

Cobre os endpoints do checklist: modelo carregado, previsao, informacoes do
modelo, alertas/dados, entrada validada (casos invalidos -> 422/404) e saida
estruturada (validada pelos schemas de resposta).
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import api as api_mod  # noqa: E402
from conftest import features_exemplo, observacoes_exemplo_json  # noqa: E402
from schemas import PrevisaoResposta  # noqa: E402


@pytest.fixture
def client(live_csv, monkeypatch):
    monkeypatch.setattr(api_mod.SERVICO, "live_csv", live_csv)
    api_mod.SERVICO.simulacao = None
    with TestClient(api_mod.app) as c:
        yield c
    api_mod.SERVICO.simulacao = None


# ------------------------------------------------------------ requisicoes validas
def test_01_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok" and r.json()["modelo_carregado"] is True


def test_02_modelo(client):
    r = client.get("/modelo")
    assert r.status_code == 200
    dados = r.json()
    assert dados["versao"] == "1.0.0"
    assert dados["alertas"]["forte"]["limiar"] == 0.28


def test_03_modelo_features(client):
    r = client.get("/modelo/features")
    assert r.status_code == 200
    assert [f["nome"] for f in r.json()][:2] == ["chuva_1h", "chuva_3h"]


def test_04_prever_features(client):
    r = client.post("/prever", json={"features": features_exemplo()})
    assert r.status_code == 200, r.text
    dados = PrevisaoResposta(**r.json())
    assert dados.probabilidades.forte == pytest.approx(0.2226, abs=1e-4)
    assert dados.nivel == "atencao_chuva_moderada_ou_forte"


def test_05_prever_lote(client):
    r = client.post("/prever/lote", json={"itens": [features_exemplo()] * 5})
    assert r.status_code == 200
    assert r.json()["total"] == 5


def test_06_prever_observacoes(client):
    r = client.post("/prever/observacoes", json={"observacoes": observacoes_exemplo_json()})
    assert r.status_code == 200, r.text
    dados = PrevisaoResposta(**r.json())
    assert dados.referencia_utc.startswith("2021-11-12T03:00")
    assert dados.features is not None and len(dados.features) == 33


def test_07_prever_atual(client):
    r = client.get("/prever/atual")
    assert r.status_code == 200, r.text
    assert r.json()["nivel_chuva"] == "monitoramento"


def test_08_simular_e_restaurar(client):
    r = client.post("/prever/simular", json={"cenario": "chuva_forte"})
    assert r.status_code == 200 and r.json()["simulado"] is True
    assert client.get("/prever/atual").json()["nivel_chuva"] == "alerta"
    r = client.post("/prever/simular", json={"cenario": "real"})
    assert r.status_code == 200 and r.json()["simulado"] is False


def test_09_alertas_atual(client):
    r = client.get("/alertas/atual")
    assert r.status_code == 200
    assert set(r.json()["alertas"]) == {"chuva_forte", "chuva_moderada_ou_forte"}


def test_10_alerta_bairro(client):
    r = client.get("/alertas/bairros/Boa Viagem")
    assert r.status_code == 200
    assert r.json()["slug"] == "boa-viagem"


def test_11_alertas_bairros_filtrados(client):
    r = client.get("/alertas/bairros", params={"nivel_risco": "alto"})
    assert r.status_code == 200
    assert all(b["risco_bairro"]["nivel"] == "alto" for b in r.json()["bairros"])


def test_12_observacoes_recentes(client):
    r = client.get("/observacoes/recentes", params={"horas": 25})
    assert r.status_code == 200
    assert r.json()["pronto_para_prever"] is True


# ----------------------------------------------------------- casos invalidos
def test_13_feature_ausente_422(client):
    feats = features_exemplo()
    del feats["umid_pct"]
    r = client.post("/prever", json={"features": feats})
    assert r.status_code == 422
    assert "umid_pct" in r.text


def test_14_feature_fora_da_faixa_422(client):
    r = client.post("/prever", json={"features": {**features_exemplo(), "umid_pct": 130}})
    assert r.status_code == 422


def test_15_campo_extra_422(client):
    r = client.post("/prever", json={"features": {**features_exemplo(), "vento": 3}})
    assert r.status_code == 422


def test_16_corpo_vazio_e_json_quebrado_422(client):
    assert client.post("/prever", json={}).status_code == 422
    r = client.post("/prever", content="{nao e json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422


def test_17_observacoes_com_lacuna_422(client):
    obs = observacoes_exemplo_json()
    del obs[-2]
    r = client.post("/prever/observacoes", json={"observacoes": obs})
    assert r.status_code == 422
    assert "horas seguidas" in r.text


def test_18_observacoes_insuficientes_422(client):
    r = client.post("/prever/observacoes", json={"observacoes": observacoes_exemplo_json()[:10]})
    assert r.status_code == 422


def test_19_cenario_invalido_422(client):
    assert client.post("/prever/simular", json={"cenario": "tempestade"}).status_code == 422


def test_20_bairro_inexistente_404(client):
    r = client.get("/alertas/bairros/Atlantida")
    assert r.status_code == 404


def test_21_parametro_invalido_422(client):
    assert client.get("/observacoes/recentes", params={"horas": 0}).status_code == 422
    assert client.get("/alertas/bairros", params={"nivel_risco": "altissimo"}).status_code == 422


def test_22_buffer_com_lacuna_422(client, live_csv):
    linhas = live_csv.read_text(encoding="utf-8").splitlines()
    del linhas[-3]
    live_csv.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    r = client.get("/prever/atual")
    assert r.status_code == 422
    assert "coletar=true" in r.json()["detail"]


def test_23_documentacao_openapi(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    caminhos = r.json()["paths"]
    for rota in ("/prever", "/prever/observacoes", "/modelo", "/alertas/bairros/{bairro}"):
        assert rota in caminhos
