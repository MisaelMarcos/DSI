"""Cliente para consultar a previsao de chuva (3h) do modulo de ML.

Tenta primeiro a API FastAPI (ML_API_URL, padrao http://localhost:8000).
Se a API estiver fora do ar, tenta inferencia local usando os artefatos em
src/backend/ml/ ou o cache src/backend/ml/outputs/previsao.json.
Se nenhuma fonte estiver disponivel, degrada de forma segura sem quebrar o
fluxo de risco por bairro.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parents[2]
ML_DIR = REPO_ROOT / "src" / "backend" / "ml"
PREVISAO_JSON_PATH = ML_DIR / "outputs" / "previsao.json"
LIVE_CSV_PATH = REPO_ROOT / "dados" / "clima" / "observacoes_inmet_a301.csv"
MODELO_PATH = ML_DIR / "modelo_final" / "modelo_chuva.json"

DEFAULT_ML_API_URL = os.environ.get("ML_API_URL", "http://localhost:8000")


def _resumir_resposta(dados: dict, origem: str) -> dict:
    """Resume a resposta de /prever/atual (modelo final: Logistic Regression do PSI3)."""
    nivel_chuva = dados.get("nivel_chuva")
    if nivel_chuva not in {"alerta", "monitoramento", "sem_alerta"}:
        nivel_chuva = "sem_previsao"
    alertas = dados.get("alertas") or {}
    return {
        "disponivel": nivel_chuva != "sem_previsao",
        "origem": origem,
        "gerado_em": dados.get("gerado_em"),
        "referencia_utc": dados.get("referencia_utc"),
        "modelo_versao": (dados.get("modelo") or {}).get("versao"),
        "nivel_chuva": nivel_chuva,
        "nivel_modelo": dados.get("nivel"),
        "alerta": bool((alertas.get("chuva_forte") or {}).get("ativo")),
        "monitoramento": bool((alertas.get("chuva_moderada_ou_forte") or {}).get("ativo")),
        "probabilidades": dados.get("probabilidades"),
        "prob_forte": dados.get("prob_forte"),
        "prob_moderada_ou_forte": dados.get("prob_moderada_ou_forte"),
        "chances_estimadas": dados.get("chances_estimadas"),
        "simulado": bool(dados.get("simulado")),
        "observacao": dados.get("observacao", {}),
        "recomendacao": dados.get(
            "recomendacao",
            "Sem indicativo de chuva relevante nas proximas 3 horas.",
        ),
    }


def _tentar_inferencia_local() -> dict | None:
    if PREVISAO_JSON_PATH.exists():
        try:
            dados = json.loads(PREVISAO_JSON_PATH.read_text(encoding="utf-8"))
            if "nivel_chuva" in dados and "probabilidades" in dados:
                return _resumir_resposta(dados, origem="arquivo_previsao")
        except Exception:  # noqa: BLE001
            pass

    if MODELO_PATH.exists() and LIVE_CSV_PATH.exists():
        try:
            if str(ML_DIR) not in sys.path:
                sys.path.insert(0, str(ML_DIR))
            from predict import prever_arquivo  # type: ignore[import-not-found]

            dados = prever_arquivo(LIVE_CSV_PATH)
            return _resumir_resposta(dados, origem="inferencia_local")
        except Exception:  # noqa: BLE001
            return None

    return None


def consultar_previsao(
    api_url: str | None = None,
    timeout: int = 5,
    usar_fallback_local: bool = True,
) -> dict:
    """Consulta a previsao de 3h na API do ML com fallback e degradacao segura."""
    url_base = (api_url or DEFAULT_ML_API_URL).rstrip("/")
    erro_api = None

    try:
        resp = requests.get(
            f"{url_base}/prever/atual",
            timeout=timeout,
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()
        dados = resp.json()
        return _resumir_resposta(dados, origem=f"api ({url_base})")
    except Exception as exc:  # noqa: BLE001
        erro_api = str(exc)

    if usar_fallback_local:
        local = _tentar_inferencia_local()
        if local is not None:
            local["aviso_api"] = f"API indisponivel ({erro_api}); usando dados locais."
            return local

    return {
        "disponivel": False,
        "origem": "indisponivel",
        "gerado_em": None,
        "modelo_versao": None,
        "nivel_chuva": "sem_previsao",
        "nivel_modelo": None,
        "alerta": False,
        "monitoramento": False,
        "probabilidades": None,
        "prob_forte": None,
        "prob_moderada_ou_forte": None,
        "chances_estimadas": None,
        "simulado": False,
        "observacao": {},
        "recomendacao": (
            "Previsao de chuva indisponivel no momento. "
            "Exibindo apenas o risco historico do bairro."
        ),
        "erro": erro_api,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Consulta a previsao de chuva (3h) do modelo de ML."
    )
    parser.add_argument("--url", default=DEFAULT_ML_API_URL)
    parser.add_argument("--timeout", type=int, default=5)
    parser.add_argument(
        "--sem-fallback-local",
        action="store_true",
        help="Nao tenta ler outputs/previsao.json ou rodar predict.py se a API falhar.",
    )
    args = parser.parse_args()

    resultado = consultar_previsao(
        api_url=args.url,
        timeout=args.timeout,
        usar_fallback_local=not args.sem_fallback_local,
    )
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
