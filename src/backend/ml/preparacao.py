"""Preparacao das observacoes horarias e calculo das 33 features do modelo final.

Porte fiel de `PSI3/ml/data.py::ler_csv` (tratamento) e
`PSI3/ml/features.py::construir_features` (somente a parte de features, sem
alvos), para que o backend do app calcule exatamente as mesmas entradas usadas
no treino da Logistic Regression. So depende de numpy e pandas.

Diferenca intencional em relacao ao PSI3 (documentada em docs/api-ml.md):
amplitudes intra-horarias (`amp_*`) ficam NaN quando a fonte nao informa
max./min. da hora (ex.: backfill do Open-Meteo). A inferencia troca esse NaN
pela media do treino (contribuicao neutra) e avisa na resposta, em vez de usar
0, que no espaco padronizado vira um valor extremo (z ~ -2 para a pressao).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd

TIMEZONE = "America/Recife"

# Colunas de estado obrigatorias (sem elas a hora nao entra na previsao).
COLUNAS_ESTADO = ["pressao_mb", "temp_c", "temp_orvalho_c", "umid_pct"]

# Extremos da hora anterior (opcionais; alimentam as amplitudes amp_*).
COLUNAS_EXTREMOS = [
    "pressao_max_mb",
    "pressao_min_mb",
    "temp_max_c",
    "temp_min_c",
    "orvalho_max_c",
    "orvalho_min_c",
    "umid_max_pct",
    "umid_min_pct",
]

COLUNAS_OBSERVACAO = ["datetime", "precip_mm", *COLUNAS_ESTADO, *COLUNAS_EXTREMOS]

# Mesmo forward-fill causal do PSI3 (data.COLUNAS_INTERPOLADAS).
COLUNAS_FFILL = [*COLUNAS_ESTADO, *COLUNAS_EXTREMOS]

# Faixas fisicas plausiveis para a estacao A301 (Recife). Leituras fora delas
# sao tratadas como ausentes (ex.: sensor zerado pelo coletor).
FAIXAS_FISICAS: dict[str, tuple[float, float]] = {
    "precip_mm": (0.0, 200.0),
    "pressao_mb": (950.0, 1050.0),
    "pressao_max_mb": (950.0, 1050.0),
    "pressao_min_mb": (950.0, 1050.0),
    "temp_c": (5.0, 50.0),
    "temp_max_c": (5.0, 50.0),
    "temp_min_c": (5.0, 50.0),
    "temp_orvalho_c": (0.0, 40.0),
    "orvalho_max_c": (0.0, 40.0),
    "orvalho_min_c": (0.0, 40.0),
    "umid_pct": (0.0, 100.0),
    "umid_max_pct": (0.0, 100.0),
    "umid_min_pct": (0.0, 100.0),
}

# Cabecalhos do INMET (CSV bruto de 20 colunas e esquema consolidado do PSI3).
_COLUNAS_INMET_BRUTO_20 = [
    "indice", "data", "hora_utc", "precip_mm", "pressao_mb", "pressao_max_mb",
    "pressao_min_mb", "temp_c", "temp_orvalho_c", "temp_max_c", "temp_min_c",
    "orvalho_max_c", "orvalho_min_c", "umid_max_pct", "umid_min_pct", "umid_pct",
    "vento_dir_gr", "vento_rajada_ms", "vento_vel_ms", "datetime",
]
_MAPA_CONSOLIDADO = {
    "PRECIPITAÇÃO TOTAL, HORÁRIO (mm)": "precip_mm",
    "PRESSAO ATMOSFERICA AO NIVEL DA ESTACAO, HORARIA (mB)": "pressao_mb",
    "PRESSÃO ATMOSFERICA MAX.NA HORA ANT. (AUT) (mB)": "pressao_max_mb",
    "PRESSÃO ATMOSFERICA MIN. NA HORA ANT. (AUT) (mB)": "pressao_min_mb",
    "TEMPERATURA DO AR - BULBO SECO, HORARIA (°C)": "temp_c",
    "TEMPERATURA DO PONTO DE ORVALHO (°C)": "temp_orvalho_c",
    "TEMPERATURA MÁXIMA NA HORA ANT. (AUT) (°C)": "temp_max_c",
    "TEMPERATURA MÍNIMA NA HORA ANT. (AUT) (°C)": "temp_min_c",
    "TEMPERATURA ORVALHO MAX. NA HORA ANT. (AUT) (°C)": "orvalho_max_c",
    "TEMPERATURA ORVALHO MIN. NA HORA ANT. (AUT) (°C)": "orvalho_min_c",
    "UMIDADE REL. MAX. NA HORA ANT. (AUT) (%)": "umid_max_pct",
    "UMIDADE REL. MIN. NA HORA ANT. (AUT) (%)": "umid_min_pct",
    "UMIDADE RELATIVA DO AR, HORARIA (%)": "umid_pct",
}


def _converter_numero(serie: pd.Series) -> pd.Series:
    """Converte numeros, aceitando virgula decimal e marcadores de ausencia do INMET."""
    if pd.api.types.is_numeric_dtype(serie):
        valores = pd.to_numeric(serie, errors="coerce").astype(float)
        return valores.mask(valores <= -9999)
    texto = serie.astype("string").str.strip()
    texto = texto.replace(
        {"": pd.NA, "-": pd.NA, "--": pd.NA, "NaN": pd.NA, "nan": pd.NA,
         "null": pd.NA, "None": pd.NA, "-9999": pd.NA, "-9999,0": pd.NA,
         "-9999.0": pd.NA}
    )
    tem_virgula = texto.str.contains(",", na=False)
    texto = texto.mask(
        tem_virgula,
        texto.str.replace(".", "", regex=False).str.replace(",", ".", regex=False),
    )
    return pd.to_numeric(texto, errors="coerce").astype(float)


def normalizar_colunas(df: pd.DataFrame) -> pd.DataFrame:
    """Aceita o CSV bruto do INMET (20 colunas), o consolidado do PSI3 ou o CSV ao vivo."""
    cols = list(df.columns)
    if len(cols) == len(_COLUNAS_INMET_BRUTO_20) and cols[-1] == "datetime" and "Data" in cols:
        df = df.copy()
        df.columns = _COLUNAS_INMET_BRUTO_20
        return df
    if any(c in df.columns for c in _MAPA_CONSOLIDADO):
        return df.rename(columns=_MAPA_CONSOLIDADO)
    return df


def preparar_observacoes(df_bruto: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Trata observacoes horarias como o PSI3 (`data.ler_csv`) e devolve (df, avisos).

    - `datetime` e convertido para UTC; linhas sem data sao descartadas;
    - duplicatas de horario ficam com a ultima leitura;
    - leituras fora das faixas fisicas viram ausentes (com aviso);
    - `precip_mm_limpa` = chuva com ausencias = 0 (so para features);
    - estado e extremos recebem forward-fill (so usa o passado);
    - horas sem leitura de estado, mesmo apos o ffill, sao descartadas.
    """
    avisos: list[str] = []
    df = normalizar_colunas(df_bruto).copy()
    if "datetime" not in df.columns:
        raise ValueError("As observacoes precisam da coluna 'datetime'.")
    faltando = [c for c in ["precip_mm", *COLUNAS_ESTADO] if c not in df.columns]
    if faltando:
        raise ValueError(f"Colunas obrigatorias ausentes nas observacoes: {faltando}")

    df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce", utc=True)
    df = df.dropna(subset=["datetime"])
    df = df.sort_values("datetime").drop_duplicates("datetime", keep="last")

    for coluna in COLUNAS_EXTREMOS:
        if coluna not in df.columns:
            df[coluna] = np.nan

    for coluna in ["precip_mm", *COLUNAS_FFILL]:
        df[coluna] = _converter_numero(df[coluna])
        minimo, maximo = FAIXAS_FISICAS[coluna]
        fora = df[coluna].notna() & ~df[coluna].between(minimo, maximo)
        if fora.any():
            avisos.append(
                f"{int(fora.sum())} leitura(s) de '{coluna}' fora da faixa "
                f"[{minimo:g}, {maximo:g}] foram tratadas como ausentes."
            )
            df.loc[fora, coluna] = np.nan

    df["precip_mm_limpa"] = df["precip_mm"].fillna(0.0)
    for coluna in COLUNAS_FFILL:
        df[coluna] = df[coluna].ffill()
    df = df.dropna(subset=COLUNAS_ESTADO)

    df["datetime_utc"] = df["datetime"]
    df["datetime_local"] = df["datetime"].dt.tz_convert(TIMEZONE)
    df["ano"] = df["datetime_local"].dt.year
    return df.reset_index(drop=True), avisos


def ler_csv_bruto(caminho: str | Path) -> pd.DataFrame:
    """Le o CSV como texto (UTF-8 ou latin1, como os arquivos do INMET)."""
    caminho = Path(caminho)
    if not caminho.exists():
        raise FileNotFoundError(f"Observacoes nao encontradas: {caminho}")
    try:
        return pd.read_csv(caminho, dtype=str, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(caminho, dtype=str, encoding="latin1")


def ler_observacoes(caminho: str | Path) -> tuple[pd.DataFrame, list[str]]:
    """Le um CSV (ao vivo, bruto do INMET ou consolidado) e aplica `preparar_observacoes`."""
    return preparar_observacoes(ler_csv_bruto(caminho))


def observacoes_de_registros(registros: Iterable[dict]) -> pd.DataFrame:
    """Monta o DataFrame bruto a partir de dicionarios (ex.: corpo JSON da API)."""
    df = pd.DataFrame(list(registros))
    for coluna in COLUNAS_OBSERVACAO:
        if coluna not in df.columns:
            df[coluna] = np.nan
    return df


# ---------------------------------------------------------------------------
# Features (porte de PSI3/ml/features.py::construir_features, sem os alvos)
# ---------------------------------------------------------------------------


def _rolling(serie: pd.Series, janela: int, funcao: str = "sum") -> pd.Series:
    return getattr(serie.rolling(janela, min_periods=1), funcao)()


def _serie_horaria(df: pd.DataFrame, coluna: str) -> pd.Series:
    return pd.Series(
        df[coluna].to_numpy(), index=pd.DatetimeIndex(df["datetime_utc"])
    ).asfreq("h")


def _delta_horas(df: pd.DataFrame, coluna: str, horas: int) -> pd.Series:
    index = pd.DatetimeIndex(df["datetime_utc"])
    serie = _serie_horaria(df, coluna)
    return (serie - serie.shift(horas)).reindex(index).fillna(0.0)


def construir_features(df_tratado: pd.DataFrame) -> pd.DataFrame:
    """Adiciona as 33 features do modelo (todas com dados ate a hora t)."""
    df = df_tratado.copy()
    chuva = df["precip_mm_limpa"].astype(float)
    index = pd.DatetimeIndex(df["datetime_utc"])
    chuva_horaria = _serie_horaria(df, "precip_mm_limpa").fillna(0.0)

    df["chuva_1h"] = chuva
    for janela in (3, 6, 12, 24):
        df[f"chuva_{janela}h"] = _rolling(chuva_horaria, janela).reindex(index).to_numpy()
    df["chuva_max_3h"] = _rolling(chuva_horaria, 3, "max").reindex(index).to_numpy()
    df["chuva_max_6h"] = _rolling(chuva_horaria, 6, "max").reindex(index).to_numpy()
    for lag in (1, 3, 6, 12, 24):
        df[f"chuva_lag_{lag}h"] = chuva_horaria.shift(lag).reindex(index).fillna(0.0).to_numpy()

    df["pressao_delta_1h"] = _delta_horas(df, "pressao_mb", 1).to_numpy()
    df["pressao_delta_3h"] = _delta_horas(df, "pressao_mb", 3).to_numpy()
    df["pressao_delta_6h"] = _delta_horas(df, "pressao_mb", 6).to_numpy()

    temp = df["temp_c"].astype(float)
    orvalho = df["temp_orvalho_c"].astype(float)
    df["orvalho_depressao"] = temp - orvalho
    df["temp_delta_1h"] = _delta_horas(df, "temp_c", 1).to_numpy()
    df["temp_delta_3h"] = _delta_horas(df, "temp_c", 3).to_numpy()
    df["orvalho_delta_3h"] = _delta_horas(df, "temp_orvalho_c", 3).to_numpy()

    df["umid_delta_1h"] = _delta_horas(df, "umid_pct", 1).to_numpy()
    df["umid_delta_3h"] = _delta_horas(df, "umid_pct", 3).to_numpy()

    # Amplitudes da hora anterior. NaN quando a fonte nao traz max./min.
    # (ver docstring do modulo: a inferencia aplica imputacao neutra).
    df["amp_temp_1h"] = df["temp_max_c"].astype(float) - df["temp_min_c"].astype(float)
    df["amp_pressao_1h"] = df["pressao_max_mb"].astype(float) - df["pressao_min_mb"].astype(float)
    df["amp_umid_1h"] = df["umid_max_pct"].astype(float) - df["umid_min_pct"].astype(float)

    hora = df["datetime_local"].dt.hour.astype(float)
    mes = df["datetime_local"].dt.month.astype(float)
    df["hora_sin"] = np.sin(2 * np.pi * hora / 24.0)
    df["hora_cos"] = np.cos(2 * np.pi * hora / 24.0)
    df["mes_sin"] = np.sin(2 * np.pi * mes / 12.0)
    df["mes_cos"] = np.cos(2 * np.pi * mes / 12.0)
    df["estacao_chuvosa"] = mes.isin([4, 5, 6, 7]).astype(int)
    return df
