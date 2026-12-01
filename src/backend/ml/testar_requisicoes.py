"""Dispara requisicoes de teste contra a API em execucao e gera um relatorio.

Com a API no ar (python -m uvicorn api:app --host 0.0.0.0 --port 8000), rode
a partir de src/backend/ml:

    python testar_requisicoes.py                      # http://localhost:8000
    python testar_requisicoes.py --url http://192.168.0.10:8000

Faz 20 requisicoes (12 validas e 8 invalidas), confere o status HTTP esperado
e salva outputs/relatorio_requisicoes.md com o resultado de cada uma.
Termina com codigo 1 se alguma nao der o status esperado.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR / "tests"))
from conftest import features_exemplo, observacoes_exemplo_json  # noqa: E402

SAIDA = BASE_DIR / "outputs" / "relatorio_requisicoes.md"


def casos() -> list[dict]:
    feats = features_exemplo()
    obs = observacoes_exemplo_json()
    sem_umidade = {k: v for k, v in feats.items() if k != "umid_pct"}
    obs_lacuna = obs[:-3] + obs[-2:]
    return [
        # ---- validas
        {"nome": "Saúde do serviço", "metodo": "GET", "rota": "/health", "esperado": 200,
         "checar": lambda d: d["modelo_carregado"] is True},
        {"nome": "Informações do modelo", "metodo": "GET", "rota": "/modelo", "esperado": 200,
         "checar": lambda d: d["versao"] == "1.0.0"},
        {"nome": "Lista das 33 features", "metodo": "GET", "rota": "/modelo/features", "esperado": 200,
         "checar": lambda d: len(d) == 33},
        {"nome": "Prever com 33 features", "metodo": "POST", "rota": "/prever", "corpo": {"features": feats},
         "esperado": 200, "checar": lambda d: d["nivel"] == "atencao_chuva_moderada_ou_forte"},
        {"nome": "Prever em lote (3)", "metodo": "POST", "rota": "/prever/lote",
         "corpo": {"itens": [feats] * 3}, "esperado": 200, "checar": lambda d: d["total"] == 3},
        {"nome": "Prever a partir de 32 h de observações", "metodo": "POST", "rota": "/prever/observacoes",
         "corpo": {"observacoes": obs}, "esperado": 200,
         "checar": lambda d: abs(d["probabilidades"]["forte"] - 0.2226) < 1e-4},
        {"nome": "Simular chuva forte", "metodo": "POST", "rota": "/prever/simular",
         "corpo": {"cenario": "chuva_forte"}, "esperado": 200, "checar": lambda d: d["nivel_chuva"] == "alerta"},
        {"nome": "Previsão atual (simulada)", "metodo": "GET", "rota": "/prever/atual", "esperado": 200,
         "checar": lambda d: d["simulado"] is True},
        {"nome": "Alerta da cidade", "metodo": "GET", "rota": "/alertas/atual", "esperado": 200,
         "checar": lambda d: d["nivel_chuva"] == "alerta"},
        {"nome": "Alerta de Boa Viagem", "metodo": "GET", "rota": "/alertas/bairros/Boa Viagem", "esperado": 200,
         "checar": lambda d: d["slug"] == "boa-viagem"},
        {"nome": "Bairros de risco alto", "metodo": "GET", "rota": "/alertas/bairros?nivel_risco=alto",
         "esperado": 200, "checar": lambda d: d["total"] > 0},
        {"nome": "Simular chuva moderada", "metodo": "POST",
         "rota": "/prever/simular", "corpo": {"cenario": "monitoramento"}, "esperado": 200,
         "checar": lambda d: d["nivel_chuva"] == "monitoramento"},
        # ---- invalidas
        {"nome": "Feature ausente (umid_pct)", "metodo": "POST", "rota": "/prever",
         "corpo": {"features": sem_umidade}, "esperado": 422},
        {"nome": "Umidade 130%", "metodo": "POST", "rota": "/prever",
         "corpo": {"features": {**feats, "umid_pct": 130}}, "esperado": 422},
        {"nome": "Campo desconhecido", "metodo": "POST", "rota": "/prever",
         "corpo": {"features": {**feats, "vento": 3}}, "esperado": 422},
        {"nome": "Seno/cosseno da hora incoerentes", "metodo": "POST", "rota": "/prever",
         "corpo": {"features": {**feats, "hora_sin": 0.9, "hora_cos": 0.9}}, "esperado": 422},
        {"nome": "Observações com lacuna", "metodo": "POST", "rota": "/prever/observacoes",
         "corpo": {"observacoes": obs_lacuna}, "esperado": 422},
        {"nome": "Só 10 horas de observações", "metodo": "POST", "rota": "/prever/observacoes",
         "corpo": {"observacoes": obs[:10]}, "esperado": 422},
        {"nome": "Cenário de simulação inexistente", "metodo": "POST", "rota": "/prever/simular",
         "corpo": {"cenario": "tempestade"}, "esperado": 422},
        {"nome": "Bairro inexistente", "metodo": "GET", "rota": "/alertas/bairros/Atlantida", "esperado": 404},
    ]


def executar(url: str) -> list[dict]:
    resultados = []
    sessao = requests.Session()
    try:
        for caso in casos():
            inicio = time.perf_counter()
            try:
                resp = sessao.request(caso["metodo"], url + caso["rota"], json=caso.get("corpo"), timeout=15)
                ms = (time.perf_counter() - inicio) * 1000
                try:
                    dados = resp.json()
                except ValueError:
                    dados = {"texto": resp.text[:200]}
                ok = resp.status_code == caso["esperado"]
                if ok and "checar" in caso:
                    try:
                        ok = bool(caso["checar"](dados))
                    except Exception:  # noqa: BLE001
                        ok = False
                resumo = dados.get("detail") if isinstance(dados, dict) and "detail" in dados else (
                    dados.get("nivel") or dados.get("status") or dados.get("slug") or dados.get("total") or dados.get("versao")
                    if isinstance(dados, dict) else f"{len(dados)} itens"
                )
                resultados.append({**caso, "status": resp.status_code, "ms": ms, "ok": ok, "resumo": resumo})
            except requests.RequestException as exc:
                resultados.append({**caso, "status": "erro", "ms": 0.0, "ok": False, "resumo": str(exc)})
    finally:
        # devolve a API ao modo real (pode dar 422/503 se ainda nao houver buffer ao vivo)
        try:
            sessao.post(url + "/prever/simular", json={"cenario": "real"}, timeout=30)
        except requests.RequestException:
            pass
    return resultados


def _curto(valor) -> str:
    texto = json.dumps(valor, ensure_ascii=False) if not isinstance(valor, str) else valor
    texto = texto.replace("|", "/").replace("\n", " ")
    return texto[:110] + ("…" if len(texto) > 110 else "")


def relatorio(url: str, resultados: list[dict]) -> str:
    aprovados = sum(r["ok"] for r in resultados)
    linhas = [
        "# Requisições de teste da API de previsão",
        "",
        f"- Servidor: `{url}`",
        f"- Executado em: {datetime.now():%d/%m/%Y %H:%M:%S}",
        f"- Resultado: **{aprovados} de {len(resultados)}** com o status esperado",
        "",
        "| # | Caso | Requisição | Esperado | Recebido | Tempo | OK | Resposta (resumo) |",
        "|---:|---|---|---:|---:|---:|:---:|---|",
    ]
    for i, r in enumerate(resultados, 1):
        linhas.append(
            f"| {i} | {r['nome']} | `{r['metodo']} {r['rota']}` | {r['esperado']} | {r['status']} | "
            f"{r['ms']:.0f} ms | {'✅' if r['ok'] else '❌'} | {_curto(r['resumo'])} |"
        )
    return "\n".join(linhas) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Requisicoes de teste contra a API de previsao.")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--saida", type=Path, default=SAIDA)
    args = parser.parse_args()
    url = args.url.rstrip("/")

    resultados = executar(url)
    texto = relatorio(url, resultados)
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(texto, encoding="utf-8")
    print(texto)
    print(f"Relatorio salvo em {args.saida}")
    return 0 if all(r["ok"] for r in resultados) else 1


if __name__ == "__main__":
    raise SystemExit(main())
