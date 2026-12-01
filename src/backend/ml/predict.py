"""Previsao por linha de comando com o modelo final (Logistic Regression do PSI3).

Le as observacoes horarias (CSV ao vivo do coletor, CSV bruto do INMET ou o
consolidado do PSI3), preve a ultima hora e imprime/salva o JSON no mesmo
formato de `GET /prever/atual`.

Uso (a partir de src/backend/ml):
    python predict.py
    python predict.py --csv ../../../dados/clima/observacoes_inmet_a301.csv
    python predict.py --saida outputs/previsao.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from inferencia import carregar_modelo
from preparacao import ler_csv_bruto
from servico import LIVE_CSV


def prever_arquivo(caminho: str | Path = LIVE_CSV) -> dict:
    modelo = carregar_modelo()
    return modelo.prever_de_observacoes(ler_csv_bruto(caminho))


def main() -> int:
    parser = argparse.ArgumentParser(description="Previsao de chuva (3 h) no Recife.")
    parser.add_argument("--csv", type=Path, default=LIVE_CSV)
    parser.add_argument("--saida", type=Path, default=None)
    args = parser.parse_args()

    resultado = prever_arquivo(args.csv)
    texto = json.dumps(resultado, ensure_ascii=False, indent=2)
    print(texto)
    if args.saida:
        args.saida.parent.mkdir(parents=True, exist_ok=True)
        args.saida.write_text(texto + "\n", encoding="utf-8")
        print(f"\nSalvo em {args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
