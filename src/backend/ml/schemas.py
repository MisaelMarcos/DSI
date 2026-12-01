"""Contratos de entrada (validados) e saida (estruturada) da API de previsao de chuva.

Usa so pydantic v2, entao pode ser testado sem subir o FastAPI.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    create_model,
    field_validator,
    model_validator,
)

HORAS_HISTORICO = 25
MAX_OBSERVACOES = 24 * 31
MAX_LOTE = 500

# --------------------------------------------------------------------------
# Especificacao das 33 features (ordem do modelo, descricao, unidade, faixa)
# --------------------------------------------------------------------------
FEATURES_SPEC: list[tuple[str, str, str, float, float]] = [
    ("chuva_1h", "Chuva na hora t", "mm", 0, 200),
    ("chuva_3h", "Chuva acumulada nas últimas 3 h", "mm", 0, 400),
    ("chuva_6h", "Chuva acumulada nas últimas 6 h", "mm", 0, 600),
    ("chuva_12h", "Chuva acumulada nas últimas 12 h", "mm", 0, 800),
    ("chuva_24h", "Chuva acumulada nas últimas 24 h", "mm", 0, 1000),
    ("chuva_max_3h", "Maior chuva horária nas últimas 3 h", "mm", 0, 200),
    ("chuva_max_6h", "Maior chuva horária nas últimas 6 h", "mm", 0, 200),
    ("chuva_lag_1h", "Chuva 1 h antes de t", "mm", 0, 200),
    ("chuva_lag_3h", "Chuva 3 h antes de t", "mm", 0, 200),
    ("chuva_lag_6h", "Chuva 6 h antes de t", "mm", 0, 200),
    ("chuva_lag_12h", "Chuva 12 h antes de t", "mm", 0, 200),
    ("chuva_lag_24h", "Chuva 24 h antes de t", "mm", 0, 200),
    ("pressao_mb", "Pressão atmosférica na estação", "mB", 950, 1050),
    ("pressao_delta_1h", "Variação da pressão em 1 h", "mB", -10, 10),
    ("pressao_delta_3h", "Variação da pressão em 3 h", "mB", -20, 20),
    ("pressao_delta_6h", "Variação da pressão em 6 h", "mB", -30, 30),
    ("amp_pressao_1h", "Pressão máx. − mín. na hora anterior", "mB", 0, 10),
    ("temp_c", "Temperatura do ar", "°C", 5, 50),
    ("temp_orvalho_c", "Temperatura do ponto de orvalho", "°C", 0, 40),
    ("orvalho_depressao", "Temperatura − ponto de orvalho", "°C", -2, 40),
    ("temp_delta_1h", "Variação da temperatura em 1 h", "°C", -20, 20),
    ("temp_delta_3h", "Variação da temperatura em 3 h", "°C", -20, 20),
    ("orvalho_delta_3h", "Variação do ponto de orvalho em 3 h", "°C", -20, 20),
    ("amp_temp_1h", "Temperatura máx. − mín. na hora anterior", "°C", 0, 20),
    ("umid_pct", "Umidade relativa do ar", "%", 0, 100),
    ("umid_delta_1h", "Variação da umidade em 1 h", "p.p.", -100, 100),
    ("umid_delta_3h", "Variação da umidade em 3 h", "p.p.", -100, 100),
    ("amp_umid_1h", "Umidade máx. − mín. na hora anterior", "p.p.", 0, 100),
    ("hora_sin", "Seno da hora local (ciclo diário)", "—", -1, 1),
    ("hora_cos", "Cosseno da hora local (ciclo diário)", "—", -1, 1),
    ("mes_sin", "Seno do mês (ciclo anual)", "—", -1, 1),
    ("mes_cos", "Cosseno do mês (ciclo anual)", "—", -1, 1),
    ("estacao_chuvosa", "1 se o mês é de abril a julho", "0/1", 0, 1),
]
NOMES_FEATURES = [spec[0] for spec in FEATURES_SPEC]

_campos = {
    nome: (
        float,
        Field(..., ge=minimo, le=maximo, description=f"{descricao} ({unidade})", allow_inf_nan=False),
    )
    for nome, descricao, unidade, minimo, maximo in FEATURES_SPEC
    if nome != "estacao_chuvosa"
}
_campos["estacao_chuvosa"] = (Literal[0, 1], Field(..., description="1 se o mês é de abril a julho (0/1)"))

_FeaturesBase = create_model(
    "_FeaturesBase",
    __config__=ConfigDict(extra="forbid"),
    **_campos,
)


class FeaturesModelo(_FeaturesBase):  # type: ignore[misc, valid-type]
    """As 33 features do modelo para a hora t (todas obrigatorias, sem campos extras)."""

    @model_validator(mode="after")
    def _consistencia(self):
        erros = []
        for prefixo in ("hora", "mes"):
            s, c = getattr(self, f"{prefixo}_sin"), getattr(self, f"{prefixo}_cos")
            if abs(s * s + c * c - 1.0) > 0.05:
                erros.append(f"{prefixo}_sin² + {prefixo}_cos² deve ser 1 (recebi {s * s + c * c:.3f})")
        esperado = self.temp_c - self.temp_orvalho_c
        if abs(self.orvalho_depressao - esperado) > 0.5:
            erros.append(
                f"orvalho_depressao deve ser temp_c − temp_orvalho_c ({esperado:.2f}); recebi {self.orvalho_depressao}"
            )
        if self.chuva_max_3h > self.chuva_3h + 1e-6 or self.chuva_1h > self.chuva_3h + 1e-6:
            erros.append("chuva_1h e chuva_max_3h nao podem ser maiores que chuva_3h")
        if not (self.chuva_3h <= self.chuva_6h + 1e-6 <= self.chuva_12h + 2e-6 <= self.chuva_24h + 3e-6):
            erros.append("acumulados devem crescer com a janela: chuva_3h <= 6h <= 12h <= 24h")
        mes = round(math.atan2(self.mes_sin, self.mes_cos) * 12 / (2 * math.pi)) % 12 or 12
        if int(mes in (4, 5, 6, 7)) != self.estacao_chuvosa:
            erros.append(f"estacao_chuvosa={self.estacao_chuvosa} nao confere com o mês {mes} de mes_sin/mes_cos")
        if erros:
            raise ValueError("; ".join(erros))
        return self


class PrevisaoFeaturesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    features: FeaturesModelo


class PrevisaoLoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    itens: list[FeaturesModelo] = Field(..., min_length=1, max_length=MAX_LOTE)


# --------------------------------------------------------------------------
# Observacoes horarias (a API calcula as features)
# --------------------------------------------------------------------------
class ObservacaoHoraria(BaseModel):
    """Uma hora da estacao INMET A301. Campos nulos = sensor sem leitura naquela hora."""

    model_config = ConfigDict(extra="forbid")

    datetime: AwareDatetime = Field(..., description="Hora cheia com fuso (ex.: 2026-06-01T15:00:00Z)")
    precip_mm: float | None = Field(..., ge=0, le=200, allow_inf_nan=False, description="Chuva na hora (mm)")
    pressao_mb: float | None = Field(..., ge=950, le=1050, allow_inf_nan=False)
    temp_c: float | None = Field(..., ge=5, le=50, allow_inf_nan=False)
    temp_orvalho_c: float | None = Field(..., ge=0, le=40, allow_inf_nan=False)
    umid_pct: float | None = Field(..., ge=0, le=100, allow_inf_nan=False)
    pressao_max_mb: float | None = Field(None, ge=950, le=1050, allow_inf_nan=False)
    pressao_min_mb: float | None = Field(None, ge=950, le=1050, allow_inf_nan=False)
    temp_max_c: float | None = Field(None, ge=5, le=50, allow_inf_nan=False)
    temp_min_c: float | None = Field(None, ge=5, le=50, allow_inf_nan=False)
    orvalho_max_c: float | None = Field(None, ge=0, le=40, allow_inf_nan=False)
    orvalho_min_c: float | None = Field(None, ge=0, le=40, allow_inf_nan=False)
    umid_max_pct: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)
    umid_min_pct: float | None = Field(None, ge=0, le=100, allow_inf_nan=False)

    @field_validator("datetime")
    @classmethod
    def _hora_cheia(cls, valor: datetime) -> datetime:
        if valor.minute or valor.second or valor.microsecond:
            raise ValueError("datetime deve ser uma hora cheia (minutos e segundos = 0)")
        return valor

    @model_validator(mode="after")
    def _max_min(self):
        for maximo, minimo in (
            ("pressao_max_mb", "pressao_min_mb"),
            ("temp_max_c", "temp_min_c"),
            ("orvalho_max_c", "orvalho_min_c"),
            ("umid_max_pct", "umid_min_pct"),
        ):
            a, b = getattr(self, maximo), getattr(self, minimo)
            if a is not None and b is not None and a < b:
                raise ValueError(f"{maximo} ({a}) menor que {minimo} ({b})")
        return self


class PrevisaoObservacoesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observacoes: list[ObservacaoHoraria] = Field(
        ...,
        min_length=HORAS_HISTORICO,
        max_length=MAX_OBSERVACOES,
        description=f"Pelo menos {HORAS_HISTORICO} horas seguidas terminando na hora da previsão.",
    )

    @model_validator(mode="after")
    def _janela(self):
        horas = sorted(o.datetime for o in self.observacoes)
        if len(set(horas)) != len(horas):
            raise ValueError("ha horarios repetidos nas observacoes")
        ultimas = horas[-HORAS_HISTORICO:]
        if ultimas[-1] - ultimas[0] != timedelta(hours=HORAS_HISTORICO - 1):
            raise ValueError(
                f"as ultimas {HORAS_HISTORICO} observacoes precisam ser horas seguidas "
                f"(de {ultimas[0].isoformat()} a {ultimas[-1].isoformat()} ha lacunas)"
            )
        return self


class SimulacaoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cenario: Literal["real", "monitoramento", "chuva_forte"] = "real"


# --------------------------------------------------------------------------
# Saidas
# --------------------------------------------------------------------------
class Probabilidades(BaseModel):
    sem_chuva: float = Field(..., ge=0, le=1, description="< 0,2 mm em 3 h")
    fraca: float = Field(..., ge=0, le=1, description="0,2 a 2,5 mm em 3 h")
    moderada: float = Field(..., ge=0, le=1, description="2,5 a 10 mm em 3 h")
    forte: float = Field(..., ge=0, le=1, description=">= 10 mm em 3 h")


class ChancesEstimadas(BaseModel):
    """Frequencia observada (validacao 2020) para o score do modelo. Use para exibir '% de chance'."""

    chuva: float = Field(..., ge=0, le=1)
    moderada_ou_forte: float = Field(..., ge=0, le=1)
    forte: float = Field(..., ge=0, le=1)


class AlertaInfo(BaseModel):
    ativo: bool
    probabilidade: float
    limiar: float
    descricao: str


class Alertas(BaseModel):
    chuva_forte: AlertaInfo
    chuva_moderada_ou_forte: AlertaInfo


class ModeloRef(BaseModel):
    nome: str
    versao: str


class Observacao(BaseModel):
    datetime_utc: str
    datetime_local: str
    fonte: str
    chuva_1h_mm: float
    chuva_3h_mm: float
    chuva_24h_mm: float | None = None
    temp_c: float | None = None
    umid_pct: float | None = None
    pressao_mb: float | None = None


NivelModelo = Literal["alerta_chuva_forte", "atencao_chuva_moderada_ou_forte", "sem_alerta"]
NivelChuva = Literal["alerta", "monitoramento", "sem_alerta"]


class PrevisaoResposta(BaseModel):
    gerado_em: str
    horizonte_h: int
    probabilidades: Probabilidades
    classe_mais_provavel: Literal["Sem chuva", "Fraca", "Moderada", "Forte"]
    prob_chuva: float = Field(..., description="1 − P(Sem chuva), score bruto do modelo")
    prob_moderada_ou_forte: float
    prob_forte: float
    chances_estimadas: ChancesEstimadas | None
    alertas: Alertas
    nivel: NivelModelo
    nivel_chuva: NivelChuva = Field(..., description="Nível usado pelo app e pela matriz por bairro")
    mensagem: str
    recomendacao: str
    modelo: ModeloRef
    simulado: bool = False
    cenario_simulado: str | None = None
    referencia_utc: str | None = None
    observacao: Observacao | None = None
    features: dict[str, float] | None = None
    avisos: list[str] = Field(default_factory=list)


class LoteResposta(BaseModel):
    total: int
    previsoes: list[PrevisaoResposta]


class HealthResposta(BaseModel):
    status: Literal["ok", "degradado"]
    modelo_carregado: bool
    versao: str | None
    sha256: str | None
    calibracao: bool
    observacoes_ao_vivo: bool
    simulacao_ativa: str | None
    erro: str | None


class FeatureInfo(BaseModel):
    ordem: int
    nome: str
    descricao: str
    unidade: str
    minimo: float
    maximo: float
    media_treino: float
    coeficiente_forte: float


class AlertaAtualResposta(BaseModel):
    gerado_em: str
    referencia_utc: str | None
    nivel: NivelModelo
    nivel_chuva: NivelChuva
    mensagem: str
    recomendacao: str
    alertas: Alertas
    chances_estimadas: ChancesEstimadas | None
    simulado: bool


class RiscoBairro(BaseModel):
    nivel: str
    score_risco: float
    tem_historico: bool
    ocorrencias: int
    elevacao_m: float | None


class AlertaCombinado(BaseModel):
    decisao: str
    severidade: str
    enviar_notificacao: bool
    titulo: str
    mensagem: str


class AlertaBairroResposta(BaseModel):
    bairro: str
    slug: str
    risco_bairro: RiscoBairro
    nivel_chuva: NivelChuva
    alerta_combinado: AlertaCombinado


class AlertasBairrosResposta(BaseModel):
    gerado_em: str
    nivel_chuva: NivelChuva
    total: int
    bairros: list[AlertaBairroResposta]


class ObservacoesResposta(BaseModel):
    horas: int
    inicio_utc: str | None
    fim_utc: str | None
    horas_seguidas_ate_o_fim: int
    pronto_para_prever: bool
    observacoes: list[dict]
