"""Regras dos endpoints (sem HTTP): previsao ao vivo, simulacao, alertas por bairro e dados."""

from __future__ import annotations

import pytest

from conftest import features_exemplo, observacoes_exemplo_json
from schemas import (
    AlertaAtualResposta,
    AlertaBairroResposta,
    AlertasBairrosResposta,
    FeatureInfo,
    HealthResposta,
    LoteResposta,
    ObservacoesResposta,
    PrevisaoResposta,
)
from servico import ErroServico, ServicoPrevisao


@pytest.fixture
def servico(live_csv) -> ServicoPrevisao:
    s = ServicoPrevisao(live_csv=live_csv)
    s.carregar()
    return s


def test_health_ok(servico):
    dados = HealthResposta(**servico.health())
    assert dados.status == "ok" and dados.modelo_carregado and dados.calibracao


def test_health_degradado_sem_modelo(tmp_path, live_csv):
    s = ServicoPrevisao(live_csv=live_csv)
    s.carregar(caminho=tmp_path / "nao_existe.json")
    assert s.health()["status"] == "degradado"
    with pytest.raises(ErroServico) as exc:
        s.previsao_atual()
    assert exc.value.status == 503


def test_info_e_features(servico):
    info = servico.info_modelo()
    assert info["versao"] == "1.0.0" and info["n_features"] == 33
    feats = [FeatureInfo(**f) for f in servico.features_modelo()]
    assert feats[0].nome == "chuva_1h" and len(feats) == 33


def test_prever_features_e_lote(servico):
    r = PrevisaoResposta(**servico.prever_features(features_exemplo()))
    assert r.nivel == "atencao_chuva_moderada_ou_forte"
    lote = LoteResposta(**servico.prever_lote([features_exemplo()] * 3))
    assert lote.total == 3


def test_prever_observacoes(servico):
    r = PrevisaoResposta(**servico.prever_observacoes(observacoes_exemplo_json()))
    assert r.referencia_utc.startswith("2021-11-12T03:00")


def test_previsao_atual_do_buffer(servico):
    r = PrevisaoResposta(**servico.previsao_atual())
    assert r.simulado is False
    assert r.observacao.fonte == "INMET A301"


def test_buffer_com_lacuna_da_erro_422(servico, live_csv, monkeypatch):
    linhas = live_csv.read_text(encoding="utf-8").splitlines()
    del linhas[-4]
    live_csv.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    with pytest.raises(ErroServico) as exc:
        servico.previsao_atual()
    assert exc.value.status == 422


def test_sem_buffer_e_sem_coleta_da_503(tmp_path, monkeypatch):
    import collect_inmet

    def falhar(*_, **__):
        raise RuntimeError("sem internet")

    monkeypatch.setattr(collect_inmet, "coletar_uma_vez", falhar)
    s = ServicoPrevisao(live_csv=tmp_path / "vazio.csv")
    s.carregar()
    with pytest.raises(ErroServico) as exc:
        s.previsao_atual()
    assert exc.value.status == 503


def test_simulacao_e_restauracao(servico):
    forte = PrevisaoResposta(**servico.simular("chuva_forte"))
    assert forte.simulado and forte.nivel_chuva == "alerta"
    assert servico.previsao_atual()["simulado"] is True
    moderada = PrevisaoResposta(**servico.simular("monitoramento"))
    assert moderada.nivel_chuva == "monitoramento"
    real = servico.simular("real")
    assert real["simulado"] is False and servico.simulacao is None


def test_alerta_atual(servico):
    a = AlertaAtualResposta(**servico.alerta_atual())
    assert a.nivel_chuva == "monitoramento"


def test_alerta_por_bairro_com_e_sem_acento(servico):
    com = AlertaBairroResposta(**servico.alerta_bairro("Boa Viagem"))
    assert com.slug == "boa-viagem"
    sem = servico.alerta_bairro("boa viagem")
    assert sem["slug"] == com.slug
    servico.simular("chuva_forte")
    critico = servico.alerta_bairro("Boa Viagem")
    assert critico["nivel_chuva"] == "alerta"
    assert critico["alerta_combinado"]["enviar_notificacao"] is True


def test_bairro_inexistente_da_404(servico):
    with pytest.raises(ErroServico) as exc:
        servico.alerta_bairro("Bairro Que Nao Existe")
    assert exc.value.status == 404


def test_alertas_todos_os_bairros(servico):
    todos = AlertasBairrosResposta(**servico.alertas_bairros())
    assert todos.total == 94
    altos = servico.alertas_bairros(nivel_risco="alto")
    assert 0 < altos["total"] < 94
    assert all(b["risco_bairro"]["nivel"] == "alto" for b in altos["bairros"])


def test_observacoes_recentes(servico):
    dados = ObservacoesResposta(**servico.observacoes_recentes(horas=25))
    assert dados.horas == 25
    assert dados.pronto_para_prever is True
    assert dados.horas_seguidas_ate_o_fim == 32


def test_observacoes_sem_buffer_da_404(tmp_path):
    s = ServicoPrevisao(live_csv=tmp_path / "nao_existe.csv")
    s.carregar()
    with pytest.raises(ErroServico) as exc:
        s.observacoes_recentes()
    assert exc.value.status == 404
