"""Gera modelo_final/calibracao.json: chance observada para cada score do modelo.

Por que existe
--------------
O modelo final foi treinado com `class_weight="balanced"`, que aumenta de
proposito o peso das chuvas raras. Isso e otimo para o alerta (recall alto com
os limiares do PSI3), mas as probabilidades saem bem maiores do que a
frequencia real: em 2018-2021, a media de P(Forte) e ~13,5% enquanto a chuva
forte acontece em ~1,4% das horas. Mostrar esse numero como "% de chance" no
app exageraria o risco.

Esta etapa NAO muda o modelo, os limiares nem os alertas. Ela so aprende, no
ano de validacao do PSI3 (2020, nunca usado como teste), a frequencia observada
de cada evento para cada faixa de score (regressao isotonica, monotona) e
exporta a curva como pontos (x, y). A API usa `np.interp` sobre esses pontos e
devolve o resultado em `chances_estimadas`, separado das probabilidades brutas.

Uso (a partir de src/backend/ml):
    python gerar_calibracao.py                         # usa dados/clima/recife_inmet_2019_2020.csv
    python gerar_calibracao.py --csv caminho.csv --ano 2020
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

from inferencia import CALIBRACAO_PATH, carregar_modelo
from preparacao import construir_features, ler_observacoes

REPO_ROOT = Path(__file__).resolve().parents[3]
CSV_PADRAO = REPO_ROOT / "dados" / "clima" / "recife_inmet_2019_2020.csv"

# Eventos (limites das classes do PSI3, chuva acumulada em t+1..t+3).
EVENTOS = {
    "chuva": 0.2,
    "moderada_ou_forte": 2.5,
    "forte": 10.0,
}


def acumulado_futuro_3h(df: pd.DataFrame) -> pd.Series:
    """Chuva acumulada em t+1..t+3 (bruta), como o alvo do PSI3: sem lacunas e no mesmo ano."""
    index = pd.DatetimeIndex(df["datetime_utc"])
    chuva = pd.Series(df["precip_mm"].to_numpy(), index=index).asfreq("h")
    ano = pd.Series(df["ano"].to_numpy(), index=index).asfreq("h")
    futuros = pd.concat([chuva.shift(-k).reindex(index) for k in (1, 2, 3)], axis=1)
    anos = pd.concat([ano.shift(-k).reindex(index) for k in (1, 2, 3)], axis=1)
    valido = futuros.notna().all(axis=1) & anos.eq(df["ano"].to_numpy(), axis=0).all(axis=1)
    return futuros.sum(axis=1, skipna=False).where(valido).reset_index(drop=True)


def scores_do_modelo(modelo, feats: pd.DataFrame) -> dict[str, np.ndarray]:
    X = feats[modelo.features].copy()
    for nome in ("amp_pressao_1h", "amp_temp_1h", "amp_umid_1h"):
        X[nome] = X[nome].fillna(0.0)  # mesmo tratamento do treino no PSI3
    p = modelo.prever_proba(X)
    return {
        "chuva": 1.0 - p[:, 0],
        "moderada_ou_forte": p[:, 2] + p[:, 3],
        "forte": p[:, 3],
    }


def ajustar_curva(score: np.ndarray, y: np.ndarray) -> dict:
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip", increasing=True)
    iso.fit(score, y)
    x = np.concatenate([[0.0], iso.X_thresholds_, [1.0]])
    yy = np.concatenate([[iso.y_thresholds_[0]], iso.y_thresholds_, [iso.y_thresholds_[-1]]])
    # remove pontos repetidos mantendo os extremos de cada patamar
    pontos = sorted({(round(float(a), 6), round(float(b), 6)) for a, b in zip(x, yy)})
    return {"x": [p[0] for p in pontos], "y": [p[1] for p in pontos]}


def avaliar(curva: dict, score: np.ndarray, y: np.ndarray) -> dict:
    cal = np.interp(score, curva["x"], curva["y"])
    return {
        "horas": int(len(y)),
        "frequencia_observada": round(float(y.mean()), 4),
        "media_score_bruto": round(float(score.mean()), 4),
        "media_chance_estimada": round(float(cal.mean()), 4),
        "brier_bruto": round(float(np.mean((score - y) ** 2)), 4),
        "brier_calibrado": round(float(np.mean((cal - y) ** 2)), 4),
    }


def gerar(csv: Path, ano: int, saida: Path) -> dict:
    modelo = carregar_modelo(caminho_calibracao=None)
    df, _ = ler_observacoes(csv)
    feats = construir_features(df)
    feats["acum_fut_3h"] = acumulado_futuro_3h(df)
    mascara = (feats["ano"] == ano) & feats["acum_fut_3h"].notna()
    base = feats.loc[mascara].reset_index(drop=True)
    if len(base) < 1000:
        raise SystemExit(f"Poucas horas validas em {ano}: {len(base)}.")

    scores = scores_do_modelo(modelo, base)
    eventos = {}
    for nome, limite in EVENTOS.items():
        y = (base["acum_fut_3h"] >= limite).astype(float).to_numpy()
        curva = ajustar_curva(scores[nome], y)
        eventos[nome] = {
            "limite_mm_3h": limite,
            **curva,
            "avaliacao_no_ajuste": avaliar(curva, scores[nome], y),
        }

    resultado = {
        "descricao": (
            "Frequencia observada de cada evento para cada score do modelo "
            "(regressao isotonica). Nao altera probabilidades, limiares nem alertas."
        ),
        "metodo": "IsotonicRegression (scikit-learn), interpolacao linear entre pontos",
        "periodo": f"ano {ano} (validacao do PSI3)",
        "fonte_dados": csv.name,
        "gerado_em": date.today().isoformat(),
        "modelo_versao": modelo.versao,
        "modelo_sha256": modelo.sha256,
        "eventos": eventos,
    }
    saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return resultado


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--csv", type=Path, default=CSV_PADRAO)
    parser.add_argument("--ano", type=int, default=2020)
    parser.add_argument("--saida", type=Path, default=CALIBRACAO_PATH)
    args = parser.parse_args()
    resultado = gerar(args.csv, args.ano, args.saida)
    for nome, ev in resultado["eventos"].items():
        print(nome, json.dumps(ev["avaliacao_no_ajuste"], ensure_ascii=False))
    print(f"Salvo em {args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
