"""Modelo final de chuva (Logistic Regression do PSI3) carregado a partir do JSON congelado.

O arquivo `modelo_final/modelo_chuva.json` vem do repositorio PSI3
(`ml/classification/modelo_final/`) sem alteracoes: tem as 33 features em
ordem, o StandardScaler, os coeficientes da regressao multinomial, os limiares
dos dois alertas e o `sha256` da versao congelada. A conta e a mesma de
`PSI3/ml/classification/prever.py` (so numpy), entao nao depende da versao do
scikit-learn.

Uso:
    from inferencia import carregar_modelo
    modelo = carregar_modelo()
    resultado = modelo.prever_de_observacoes(df_bruto)   # >= 25 horas seguidas
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from preparacao import construir_features, preparar_observacoes

MODELO_DIR = Path(__file__).resolve().parent / "modelo_final"
MODELO_PATH = MODELO_DIR / "modelo_chuva.json"
CALIBRACAO_PATH = MODELO_DIR / "calibracao.json"

HORAS_HISTORICO = 25  # chuva_lag_24h precisa da hora t-24
FOLGA_JANELAS_H = 6  # mesma folga de PSI3/prever.py para as janelas de 6 h
FEATURES_AMPLITUDE = ("amp_pressao_1h", "amp_temp_1h", "amp_umid_1h")

# Chaves das classes na API (o JSON do modelo usa os rotulos com espaco/acento).
CHAVES_CLASSES = {
    "Sem chuva": "sem_chuva",
    "Fraca": "fraca",
    "Moderada": "moderada",
    "Forte": "forte",
}

NIVEIS = {
    "alerta_chuva_forte": "Alerta: risco de chuva forte (>= 10 mm) nas próximas 3 horas",
    "atencao_chuva_moderada_ou_forte": "Atenção: risco de chuva moderada ou forte (>= 2,5 mm) nas próximas 3 horas",
    "sem_alerta": "Sem alerta de chuva relevante nas próximas 3 horas",
}

# Nivel usado pelo app e pela matriz de decisao por bairro (src/lib/risco.ts e
# src/backend/pipeline/verificar_alerta.py).
NIVEL_CHUVA_APP = {
    "alerta_chuva_forte": "alerta",
    "atencao_chuva_moderada_ou_forte": "monitoramento",
    "sem_alerta": "sem_alerta",
}

RECOMENDACOES = {
    "alerta_chuva_forte": (
        "Risco de chuva forte nas próximas 3 horas. Evite deslocamentos em "
        "áreas de alagamento e acompanhe a Defesa Civil."
    ),
    "atencao_chuva_moderada_ou_forte": (
        "Atenção: chance de chuva moderada ou forte nas próximas 3 horas. "
        "Acompanhe a evolução e evite áreas de alagamento."
    ),
    "sem_alerta": "Sem indicativo de chuva relevante nas próximas 3 horas.",
}


class ErroHistorico(ValueError):
    """Observacoes insuficientes para calcular as features da hora t."""


def _hash(modelo_sem_hash: dict) -> str:
    texto = json.dumps(modelo_sem_hash, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


@dataclass
class ModeloChuva:
    dados: dict
    calibracao: dict | None = None
    caminho: Path = MODELO_PATH
    _media: np.ndarray = field(init=False, repr=False)
    _escala: np.ndarray = field(init=False, repr=False)
    _coef: np.ndarray = field(init=False, repr=False)
    _intercepto: np.ndarray = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._media = np.asarray(self.dados["scaler"]["media"], dtype=float)
        self._escala = np.asarray(self.dados["scaler"]["escala"], dtype=float)
        self._coef = np.asarray(self.dados["coeficientes"], dtype=float)
        self._intercepto = np.asarray(self.dados["intercepto"], dtype=float)
        n = len(self.features)
        if self._coef.shape != (len(self.classes), n) or self._media.shape != (n,):
            raise ValueError("modelo_chuva.json com dimensoes inconsistentes.")

    # ----------------------------------------------------------------- dados
    @property
    def features(self) -> list[str]:
        return list(self.dados["features"])

    @property
    def classes(self) -> list[str]:
        return list(self.dados["classes"])

    @property
    def versao(self) -> str:
        return str(self.dados["versao"])

    @property
    def sha256(self) -> str:
        return str(self.dados["sha256"])

    @property
    def alertas(self) -> dict:
        return self.dados["alertas"]

    def media_feature(self, nome: str) -> float:
        return float(self._media[self.features.index(nome)])

    # ------------------------------------------------------------- previsao
    def prever_proba(self, X: pd.DataFrame | np.ndarray) -> np.ndarray:
        """Probabilidades das 4 classes (mesma conta do LogisticRegression multinomial)."""
        if isinstance(X, pd.DataFrame):
            faltando = [f for f in self.features if f not in X.columns]
            if faltando:
                raise ValueError(f"Features ausentes: {faltando}")
            matriz = X[self.features].to_numpy(dtype=float)
        else:
            matriz = np.atleast_2d(np.asarray(X, dtype=float))
        if not np.isfinite(matriz).all():
            raise ValueError("Ha valores ausentes ou infinitos nas features.")
        z = (matriz - self._media) / self._escala
        logits = z @ self._coef.T + self._intercepto
        logits -= logits.max(axis=1, keepdims=True)
        exp = np.exp(logits)
        return exp / exp.sum(axis=1, keepdims=True)

    def _chance_calibrada(self, evento: str, score: float) -> float | None:
        if not self.calibracao:
            return None
        curva = self.calibracao.get("eventos", {}).get(evento)
        if not curva:
            return None
        return float(np.interp(score, curva["x"], curva["y"]))

    def decidir(self, proba: np.ndarray) -> dict:
        """Transforma as 4 probabilidades na saida estruturada (classe, alertas, nivel)."""
        p = np.asarray(proba, dtype=float)
        a_forte = self.alertas["forte"]
        a_mod = self.alertas["moderada_ou_forte"]
        prob_forte = float(p[a_forte["classes"]].sum())
        prob_mod_forte = float(p[a_mod["classes"]].sum())
        prob_chuva = float(1.0 - p[self.classes.index("Sem chuva")])
        alerta_forte = prob_forte >= float(a_forte["limiar"])
        alerta_mod = prob_mod_forte >= float(a_mod["limiar"])
        nivel = (
            "alerta_chuva_forte" if alerta_forte
            else "atencao_chuva_moderada_ou_forte" if alerta_mod
            else "sem_alerta"
        )
        chances = {
            "chuva": self._chance_calibrada("chuva", prob_chuva),
            "moderada_ou_forte": self._chance_calibrada("moderada_ou_forte", prob_mod_forte),
            "forte": self._chance_calibrada("forte", prob_forte),
        }
        return {
            "probabilidades": {
                CHAVES_CLASSES[c]: round(float(v), 4) for c, v in zip(self.classes, p)
            },
            "classe_mais_provavel": self.classes[int(p.argmax())],
            "prob_chuva": round(prob_chuva, 4),
            "prob_moderada_ou_forte": round(prob_mod_forte, 4),
            "prob_forte": round(prob_forte, 4),
            "chances_estimadas": (
                {k: round(v, 4) for k, v in chances.items()}
                if all(v is not None for v in chances.values())
                else None
            ),
            "alertas": {
                "chuva_forte": {
                    "ativo": bool(alerta_forte),
                    "probabilidade": round(prob_forte, 4),
                    "limiar": float(a_forte["limiar"]),
                    "descricao": a_forte["descricao"],
                },
                "chuva_moderada_ou_forte": {
                    "ativo": bool(alerta_mod),
                    "probabilidade": round(prob_mod_forte, 4),
                    "limiar": float(a_mod["limiar"]),
                    "descricao": a_mod["descricao"],
                },
            },
            "nivel": nivel,
            "nivel_chuva": NIVEL_CHUVA_APP[nivel],
            "mensagem": NIVEIS[nivel],
            "recomendacao": RECOMENDACOES[nivel],
        }

    def _resposta(self, decisao: dict, **extra) -> dict:
        return {
            "gerado_em": datetime.now(timezone.utc).isoformat(),
            "horizonte_h": int(self.dados.get("horizonte_h", 3)),
            **decisao,
            "modelo": {"nome": "LogisticRegression multinomial", "versao": self.versao},
            "simulado": False,
            **extra,
        }

    def prever_features(self, features: dict[str, float]) -> dict:
        """Previsao a partir do vetor das 33 features ja calculadas."""
        X = pd.DataFrame([features])
        return self._resposta(self.decidir(self.prever_proba(X)[0]), avisos=[])

    def prever_lote(self, linhas: list[dict[str, float]]) -> list[dict]:
        proba = self.prever_proba(pd.DataFrame(linhas))
        return [self._resposta(self.decidir(p), avisos=[]) for p in proba]

    def features_da_ultima_hora(self, df_bruto: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, list[str]]:
        """Trata as observacoes, confere as 25 h seguidas e devolve (df, features de t, avisos)."""
        df, avisos = preparar_observacoes(df_bruto)
        if df.empty:
            raise ErroHistorico("Nenhuma observacao valida (pressao, temperatura, orvalho e umidade).")
        ultimas = df["datetime_utc"].iloc[-HORAS_HISTORICO:]
        esperado = pd.Timedelta(hours=HORAS_HISTORICO - 1)
        if len(ultimas) < HORAS_HISTORICO or (ultimas.iloc[-1] - ultimas.iloc[0]) != esperado:
            raise ErroHistorico(
                f"Sao necessarias {HORAS_HISTORICO} horas seguidas de observacoes ate o "
                f"instante da previsao; recebi {len(ultimas)} horas validas terminando em "
                f"{ultimas.iloc[-1] if len(ultimas) else '-'} (com lacunas ou incompletas)."
            )
        feats = construir_features(df.iloc[-(HORAS_HISTORICO + FOLGA_JANELAS_H):])
        linha = feats.iloc[-1].copy()
        for nome in FEATURES_AMPLITUDE:
            if pd.isna(linha[nome]):
                linha[nome] = self.media_feature(nome)
                avisos.append(
                    f"'{nome}' indisponivel (fonte sem max./min. da hora): usada a media "
                    "do treino, que nao altera a previsao para nenhum lado."
                )
        return feats, linha, avisos

    def prever_de_observacoes(self, df_bruto: pd.DataFrame) -> dict:
        """Previsao para a ultima hora de uma serie horaria de observacoes (>= 25 h seguidas)."""
        feats, linha, avisos = self.features_da_ultima_hora(df_bruto)
        X = pd.DataFrame([linha[self.features].astype(float)])
        decisao = self.decidir(self.prever_proba(X)[0])
        fonte = linha.get("fonte")
        observacao = {
            "datetime_utc": linha["datetime_utc"].isoformat(),
            "datetime_local": linha["datetime_local"].strftime("%Y-%m-%d %H:%M:%S"),
            "fonte": fonte.strip() if isinstance(fonte, str) and fonte.strip() else "INMET A301",
            "chuva_1h_mm": round(float(linha["chuva_1h"]), 2),
            "chuva_3h_mm": round(float(linha["chuva_3h"]), 2),
            "chuva_24h_mm": round(float(linha["chuva_24h"]), 2),
            "temp_c": round(float(linha["temp_c"]), 2),
            "umid_pct": round(float(linha["umid_pct"]), 2),
            "pressao_mb": round(float(linha["pressao_mb"]), 2),
        }
        return self._resposta(
            decisao,
            referencia_utc=observacao["datetime_utc"],
            observacao=observacao,
            features=X.iloc[0].round(6).to_dict(),
            avisos=avisos,
        )

    def info(self) -> dict:
        d = self.dados
        return {
            "nome": "Previsão de chuva em Recife — próximas 3 horas",
            "modelo": d["modelo"],
            "versao": d["versao"],
            "criado_em": d.get("criado_em"),
            "sha256": d["sha256"],
            "origem": "MisaelMarcos/PSI3 · ml/classification/modelo_final/modelo_chuva.json",
            "hiperparametros": d.get("hiperparametros", {}),
            "horizonte_h": d.get("horizonte_h", 3),
            "classes": [
                {"chave": CHAVES_CLASSES[c], "rotulo": c} for c in d["classes"]
            ],
            "limites_classes_mm_3h": d.get("limites_classes_mm_3h"),
            "alertas": d["alertas"],
            "treino": d.get("treino"),
            "metricas": d.get("metricas"),
            "n_features": len(d["features"]),
            "horas_historico_necessarias": HORAS_HISTORICO,
            "calibracao": (
                {
                    "disponivel": True,
                    "periodo": self.calibracao.get("periodo"),
                    "metodo": self.calibracao.get("metodo"),
                }
                if self.calibracao
                else {"disponivel": False}
            ),
        }


def carregar_modelo(
    caminho: str | Path = MODELO_PATH,
    caminho_calibracao: str | Path | None = CALIBRACAO_PATH,
) -> ModeloChuva:
    """Le o JSON, confere o hash da versao congelada e carrega a calibracao (se houver)."""
    caminho = Path(caminho)
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    esperado = dados.pop("sha256", None)
    if esperado is None or _hash(dados) != esperado:
        raise ValueError(f"{caminho.name} foi alterado depois de congelado (hash nao confere).")
    dados["sha256"] = esperado

    calibracao = None
    if caminho_calibracao is not None and Path(caminho_calibracao).exists():
        calibracao = json.loads(Path(caminho_calibracao).read_text(encoding="utf-8"))
        if calibracao.get("modelo_sha256") != esperado:
            raise ValueError("calibracao.json foi gerada para outra versao do modelo.")
    return ModeloChuva(dados=dados, calibracao=calibracao, caminho=caminho)
