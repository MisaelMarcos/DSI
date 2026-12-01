"""API FastAPI do modelo final de previsao de chuva (Logistic Regression do PSI3).

Uso (a partir de src/backend/ml):
    python -m uvicorn api:app --host 0.0.0.0 --port 8000

Documentacao interativa: http://localhost:8000/docs  (detalhes em docs/api-ml.md)
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from inferencia import HORAS_HISTORICO
from schemas import (
    AlertaAtualResposta,
    AlertaBairroResposta,
    AlertasBairrosResposta,
    FeatureInfo,
    HealthResposta,
    LoteResposta,
    ObservacoesResposta,
    PrevisaoFeaturesRequest,
    PrevisaoLoteRequest,
    PrevisaoObservacoesRequest,
    PrevisaoResposta,
    SimulacaoRequest,
)
from servico import ErroServico, ServicoPrevisao

SERVICO = ServicoPrevisao()


@asynccontextmanager
async def lifespan(app: FastAPI):
    SERVICO.carregar()
    yield


app = FastAPI(
    title="Alerta Chuva Recife — API de previsão (3 h)",
    description=(
        "Serve o modelo final do PSI3 (Logistic Regression multinomial, v1.0.0) que prevê a "
        "chuva acumulada nas próximas 3 horas em 4 classes e dispara dois alertas "
        "(moderada ou forte ≥ 2,5 mm; forte ≥ 10 mm). Ver docs/api-ml.md."
    ),
    version="2.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "status", "description": "Saúde do serviço e informações do modelo"},
        {"name": "previsao", "description": "Classificação da chuva das próximas 3 horas"},
        {"name": "alertas", "description": "Alertas da cidade e por bairro"},
        {"name": "dados", "description": "Observações usadas pelo modelo"},
    ],
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ErroServico)
async def _erro_servico(_: Request, exc: ErroServico) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content={"detail": exc.mensagem, **exc.extra})


@app.exception_handler(ValueError)
async def _erro_valor(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": str(exc)})


def _dump(modelo) -> dict:
    return modelo.model_dump()


# ------------------------------------------------------------------ status
@app.get("/", tags=["status"], summary="Atalhos da API")
def raiz() -> dict:
    return {
        "servico": "Alerta Chuva Recife — previsão de chuva (3 h)",
        "documentacao": "/docs",
        "endpoints": [
            "GET /health", "GET /modelo", "GET /modelo/features",
            "POST /prever", "POST /prever/lote", "POST /prever/observacoes",
            "GET /prever/atual", "POST /prever/simular",
            "GET /alertas/atual", "GET /alertas/bairros", "GET /alertas/bairros/{bairro}",
            "GET /observacoes/recentes",
        ],
    }


@app.get("/health", response_model=HealthResposta, tags=["status"], summary="Saúde do serviço")
def health() -> dict:
    return SERVICO.health()


@app.get("/modelo", tags=["status"], summary="Informações, limiares e métricas do modelo")
def modelo() -> dict:
    return SERVICO.info_modelo()


@app.get(
    "/modelo/features",
    response_model=list[FeatureInfo],
    tags=["status"],
    summary="As 33 features, em ordem, com faixa aceita e peso para a classe Forte",
)
def modelo_features() -> list[dict]:
    return SERVICO.features_modelo()


# ---------------------------------------------------------------- previsao
@app.post(
    "/prever",
    response_model=PrevisaoResposta,
    response_model_exclude_none=True,
    tags=["previsao"],
    summary="Classifica a chuva das próximas 3 h a partir das 33 features da hora t",
)
def prever(payload: PrevisaoFeaturesRequest) -> dict:
    return SERVICO.prever_features(_dump(payload.features))


@app.post(
    "/prever/lote",
    response_model=LoteResposta,
    response_model_exclude_none=True,
    tags=["previsao"],
    summary="Várias previsões de uma vez (até 500 vetores de features)",
)
def prever_lote(payload: PrevisaoLoteRequest) -> dict:
    return SERVICO.prever_lote([_dump(item) for item in payload.itens])


@app.post(
    "/prever/observacoes",
    response_model=PrevisaoResposta,
    response_model_exclude_none=True,
    tags=["previsao"],
    summary=f"Calcula as features a partir de ≥ {HORAS_HISTORICO} horas seguidas de observações e prevê a última hora",
)
def prever_observacoes(payload: PrevisaoObservacoesRequest) -> dict:
    registros = [obs.model_dump(mode="json") for obs in payload.observacoes]
    return SERVICO.prever_observacoes(registros)


@app.get(
    "/prever/atual",
    response_model=PrevisaoResposta,
    response_model_exclude_none=True,
    tags=["previsao"],
    summary="Previsão para a hora mais recente do buffer ao vivo (INMET A301 + backfill Open-Meteo)",
)
def prever_atual(
    coletar: bool = Query(False, description="Coleta INMET/Open-Meteo antes de prever"),
) -> dict:
    return SERVICO.previsao_atual(coletar=coletar)


@app.post(
    "/prever/simular",
    response_model=PrevisaoResposta,
    response_model_exclude_none=True,
    tags=["previsao"],
    summary="Ativa um cenário de teste (monitoramento | chuva_forte) ou volta ao real",
)
def prever_simular(payload: SimulacaoRequest) -> dict:
    return SERVICO.simular(payload.cenario)


# ----------------------------------------------------------------- alertas
@app.get(
    "/alertas/atual",
    response_model=AlertaAtualResposta,
    tags=["alertas"],
    summary="Nível de alerta de chuva da cidade agora",
)
def alertas_atual(coletar: bool = Query(False)) -> dict:
    return SERVICO.alerta_atual(coletar=coletar)


@app.get(
    "/alertas/bairros",
    response_model=AlertasBairrosResposta,
    tags=["alertas"],
    summary="Alerta combinado (chuva prevista × risco histórico) para os 94 bairros",
)
def alertas_bairros(
    nivel_risco: Literal["alto", "medio", "baixo", "sem_historico"] | None = Query(
        None, description="Filtra pelo risco histórico do bairro"
    ),
    coletar: bool = Query(False),
) -> dict:
    return SERVICO.alertas_bairros(nivel_risco=nivel_risco, coletar=coletar)


@app.get(
    "/alertas/bairros/{bairro}",
    response_model=AlertaBairroResposta,
    tags=["alertas"],
    summary="Alerta combinado para um bairro (nome, com ou sem acento, ou slug)",
)
def alerta_bairro(
    bairro: str = Path(..., min_length=2, max_length=80),
    coletar: bool = Query(False),
) -> dict:
    return SERVICO.alerta_bairro(bairro, coletar=coletar)


# ------------------------------------------------------------------- dados
@app.get(
    "/observacoes/recentes",
    response_model=ObservacoesResposta,
    tags=["dados"],
    summary="Últimas horas do buffer ao vivo e se já dá para prever",
)
def observacoes_recentes(
    horas: int = Query(HORAS_HISTORICO, ge=1, le=168, description="Quantas horas devolver"),
) -> dict:
    return SERVICO.observacoes_recentes(horas=horas)

