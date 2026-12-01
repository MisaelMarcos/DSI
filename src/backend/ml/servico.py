"""Regras de negocio da API: previsao ao vivo, simulacao, alertas por bairro e dados recentes.

Separado de `api.py` para poder ser testado sem subir o FastAPI. Erros de
dominio levantam `ErroServico(status, mensagem)`, que a API traduz em HTTP.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from inferencia import HORAS_HISTORICO, ErroHistorico, ModeloChuva, carregar_modelo
from preparacao import ler_csv_bruto, ler_observacoes, observacoes_de_registros

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parents[2]
LIVE_CSV = REPO_ROOT / "dados" / "clima" / "observacoes_inmet_a301.csv"
PIPELINE_DIR = REPO_ROOT / "src" / "backend" / "pipeline"

# Probabilidades fixas dos cenarios de teste do app. Passam pela MESMA regra de
# decisao do modelo, entao o nivel simulado respeita os limiares reais.
CENARIOS = {
    "monitoramento": {
        "proba": [0.10, 0.36, 0.40, 0.14],  # P(Mod)+P(Forte)=0,54 >= 0,49; P(Forte) < 0,28
        "observacao": {"chuva_1h_mm": 1.8, "chuva_3h_mm": 3.6, "chuva_24h_mm": 9.4},
    },
    "chuva_forte": {
        "proba": [0.03, 0.12, 0.30, 0.55],  # P(Forte)=0,55 >= 0,28
        "observacao": {"chuva_1h_mm": 12.4, "chuva_3h_mm": 24.6, "chuva_24h_mm": 41.0},
    },
}


class ErroServico(Exception):
    def __init__(self, status: int, mensagem: str, **extra):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem
        self.extra = extra


class ServicoPrevisao:
    def __init__(self, live_csv: Path = LIVE_CSV):
        self.live_csv = Path(live_csv)
        self.modelo: ModeloChuva | None = None
        self.erro: str | None = None
        self.simulacao: str | None = None

    # ------------------------------------------------------------ carga
    def carregar(self, **kwargs) -> None:
        try:
            self.modelo = carregar_modelo(**kwargs)
            self.erro = None
        except Exception as exc:  # noqa: BLE001
            self.modelo = None
            self.erro = f"{type(exc).__name__}: {exc}"

    def exigir_modelo(self) -> ModeloChuva:
        if self.modelo is None:
            raise ErroServico(503, f"Modelo nao carregado: {self.erro}")
        return self.modelo

    # ----------------------------------------------------------- consultas
    def health(self) -> dict:
        m = self.modelo
        return {
            "status": "ok" if m else "degradado",
            "modelo_carregado": m is not None,
            "versao": m.versao if m else None,
            "sha256": m.sha256 if m else None,
            "calibracao": bool(m and m.calibracao),
            "observacoes_ao_vivo": self.live_csv.exists(),
            "simulacao_ativa": self.simulacao,
            "erro": self.erro,
        }

    def info_modelo(self) -> dict:
        return self.exigir_modelo().info()

    def features_modelo(self) -> list[dict]:
        from schemas import FEATURES_SPEC

        m = self.exigir_modelo()
        idx_forte = m.classes.index("Forte")
        coef = m.dados["coeficientes"][idx_forte]
        spec = {s[0]: s for s in FEATURES_SPEC}
        return [
            {
                "ordem": i,
                "nome": nome,
                "descricao": spec[nome][1],
                "unidade": spec[nome][2],
                "minimo": spec[nome][3],
                "maximo": spec[nome][4],
                "media_treino": round(m.media_feature(nome), 6),
                "coeficiente_forte": round(float(coef[i]), 4),
            }
            for i, nome in enumerate(m.features)
        ]

    # ------------------------------------------------------------ previsoes
    def prever_features(self, features: dict[str, float]) -> dict:
        return self.exigir_modelo().prever_features(features)

    def prever_lote(self, itens: list[dict[str, float]]) -> dict:
        previsoes = self.exigir_modelo().prever_lote(itens)
        return {"total": len(previsoes), "previsoes": previsoes}

    def prever_observacoes(self, registros: list[dict]) -> dict:
        modelo = self.exigir_modelo()
        try:
            return modelo.prever_de_observacoes(observacoes_de_registros(registros))
        except ErroHistorico as exc:
            raise ErroServico(422, str(exc)) from exc

    def _garantir_observacoes(self, coletar: bool) -> None:
        precisa = coletar or not self.live_csv.exists()
        if not precisa:
            try:
                df, _ = ler_observacoes(self.live_csv)
                precisa = len(df) < HORAS_HISTORICO
            except Exception:  # noqa: BLE001
                precisa = True
        if not precisa:
            return
        try:
            from collect_inmet import coletar_uma_vez

            coletar_uma_vez(self.live_csv, garantir_janela=True)
        except Exception as exc:  # noqa: BLE001
            if not self.live_csv.exists():
                raise ErroServico(503, f"Sem observacoes locais e falha ao coletar: {exc}") from exc

    def previsao_atual(self, coletar: bool = False) -> dict:
        if self.simulacao:
            return self.previsao_simulada(self.simulacao)
        modelo = self.exigir_modelo()
        self._garantir_observacoes(coletar)
        try:
            return modelo.prever_de_observacoes(ler_csv_bruto(self.live_csv))
        except ErroHistorico as exc:
            raise ErroServico(
                422,
                f"{exc} Rode `python collect_inmet.py` ou chame /prever/atual?coletar=true.",
            ) from exc

    def previsao_simulada(self, cenario: str) -> dict:
        modelo = self.exigir_modelo()
        cfg = CENARIOS[cenario]
        agora = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        local = pd.Timestamp(agora).tz_convert("America/Recife")
        resposta = modelo._resposta(  # noqa: SLF001 - mesma montagem das previsoes reais
            modelo.decidir(np.asarray(cfg["proba"])),
            referencia_utc=agora.isoformat(),
            observacao={
                "datetime_utc": agora.isoformat(),
                "datetime_local": local.strftime("%Y-%m-%d %H:%M:%S"),
                "fonte": f"SIMULACAO ({cenario.upper()})",
                **cfg["observacao"],
            },
            avisos=["Cenario simulado para teste de gatilhos; nao e previsao real."],
        )
        resposta.update({"simulado": True, "cenario_simulado": cenario})
        return resposta

    def simular(self, cenario: str) -> dict:
        if cenario == "real":
            self.simulacao = None
            return self.previsao_atual(coletar=False)
        self.exigir_modelo()
        self.simulacao = cenario
        return self.previsao_simulada(cenario)

    # --------------------------------------------------------------- alertas
    def alerta_atual(self, coletar: bool = False) -> dict:
        p = self.previsao_atual(coletar)
        chaves = ("gerado_em", "referencia_utc", "nivel", "nivel_chuva", "mensagem",
                  "recomendacao", "alertas", "chances_estimadas", "simulado")
        return {k: p.get(k) for k in chaves}

    @staticmethod
    def _pipeline():
        if str(PIPELINE_DIR) not in sys.path:
            sys.path.insert(0, str(PIPELINE_DIR))
        import verificar_alerta  # type: ignore[import-not-found]
        from common import normalizar  # type: ignore[import-not-found]

        return verificar_alerta, normalizar

    def _combinar(self, info: dict, nivel_chuva: str) -> dict:
        verificar_alerta, _ = self._pipeline()
        decisao = verificar_alerta.decidir_alerta(
            nivel_chuva=nivel_chuva,
            nivel_bairro=info["nivel"],
            tem_historico=info["tem_historico"],
        )
        return {
            "bairro": info["bairro"],
            "slug": info["slug"],
            "risco_bairro": {
                "nivel": info["nivel"],
                "score_risco": info["score_risco"],
                "tem_historico": info["tem_historico"],
                "ocorrencias": info["ocorrencias"],
                "elevacao_m": info["elevacao_m"],
            },
            "nivel_chuva": nivel_chuva,
            "alerta_combinado": decisao,
        }

    def _scores(self) -> dict[str, dict]:
        verificar_alerta, _ = self._pipeline()
        try:
            return verificar_alerta.carregar_scores()
        except FileNotFoundError as exc:
            raise ErroServico(503, str(exc)) from exc

    def alerta_bairro(self, bairro: str, coletar: bool = False) -> dict:
        _, normalizar = self._pipeline()
        scores = self._scores()
        info = scores.get(normalizar(bairro))
        if info is None:
            info = next((v for v in scores.values() if v["slug"] == bairro.strip().lower()), None)
        if info is None:
            raise ErroServico(404, f"Bairro nao encontrado: {bairro!r}. Veja GET /alertas/bairros.")
        nivel_chuva = self.previsao_atual(coletar)["nivel_chuva"]
        return self._combinar(info, nivel_chuva)

    def alertas_bairros(self, nivel_risco: str | None = None, coletar: bool = False) -> dict:
        scores = self._scores()
        previsao = self.previsao_atual(coletar)
        itens = [
            self._combinar(info, previsao["nivel_chuva"])
            for info in sorted(scores.values(), key=lambda v: -v["score_risco"])
            if nivel_risco is None or info["nivel"] == nivel_risco
        ]
        return {
            "gerado_em": previsao["gerado_em"],
            "nivel_chuva": previsao["nivel_chuva"],
            "total": len(itens),
            "bairros": itens,
        }

    # ------------------------------------------------------------ dados
    def observacoes_recentes(self, horas: int = HORAS_HISTORICO) -> dict:
        if not self.live_csv.exists():
            raise ErroServico(
                404,
                "Ainda nao ha observacoes ao vivo. Rode `python collect_inmet.py` "
                "ou chame /prever/atual?coletar=true.",
            )
        df, _ = ler_observacoes(self.live_csv)
        recorte = df.tail(horas)
        tempos = df["datetime_utc"]
        seguidas = 0
        if len(tempos):
            diffs = tempos.diff().iloc[::-1].reset_index(drop=True)
            seguidas = 1
            for d in diffs.iloc[:-1]:
                if d != pd.Timedelta(hours=1):
                    break
                seguidas += 1
        colunas = ["datetime_utc", "precip_mm", "pressao_mb", "temp_c", "temp_orvalho_c", "umid_pct"]
        if "fonte" in recorte.columns:
            colunas.append("fonte")
        registros = []
        for _, linha in recorte[colunas].iterrows():
            item = {}
            for c in colunas:
                v = linha[c]
                if c == "datetime_utc":
                    item[c] = v.isoformat()
                elif isinstance(v, str):
                    item[c] = v
                else:
                    item[c] = None if pd.isna(v) else round(float(v), 2)
            registros.append(item)
        return {
            "horas": len(registros),
            "inicio_utc": registros[0]["datetime_utc"] if registros else None,
            "fim_utc": registros[-1]["datetime_utc"] if registros else None,
            "horas_seguidas_ate_o_fim": seguidas,
            "pronto_para_prever": seguidas >= HORAS_HISTORICO,
            "observacoes": registros,
        }
