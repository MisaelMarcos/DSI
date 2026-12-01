# Plano — integração do modelo de chuva com o app

## Status

O modelo de chuva (`src/backend/ml/`) e sua integração com o pipeline de
bairros (`src/backend/pipeline/`), Firestore (`/previsoes/atual`) e telas do
aplicativo (`Home` e `Alertas`) estão implementados.

## Arquitetura

- **Modelo (`src/backend/ml/`)**: modelo final do PSI3 (Logistic Regression
  multinomial v1.0.0, `modelo_final/modelo_chuva.json`), servido por
  `api.py` (FastAPI) e `predict.py` (CLI). Contrato completo em
  [`docs/api-ml.md`](api-ml.md).
- **Coletor (`collect_inmet.py`)**: série horária do INMET A301 (com máx./mín.
  da hora) e backfill de 48h do Open-Meteo quando faltam 25 horas seguidas.
- **API (`http://localhost:8000`)**: `GET /prever/atual`, `POST /prever`,
  `POST /prever/observacoes`, `GET /modelo`, `GET /alertas/bairros/{bairro}`, entre outros.
- **Pipeline de decisão por bairro (`src/backend/pipeline/`)**:
  - `consultar_previsao.py`: consulta a API (`ML_API_URL`) com timeout e
    fallback para `outputs/previsao.json` ou inferência local.
  - `verificar_alerta.py`: cruza o `nivel_chuva` com o `score_risco` de
    `data/score_bairro.csv` (a mesma matriz é usada por `GET /alertas/bairros`).
- **Firestore e App (`scripts/sync-previsao.mjs`, `src/services/previsao.ts`)**:
  - Publica a previsão em `/previsoes/atual` via Admin REST (mantendo
    `firestore.rules` somente leitura no cliente).
  - As telas `Home` e `Alertas` mostram as chances calibradas e a decisão
    combinada (`combinarPrevisaoERisco`).

## O que o modelo responde

Chuva acumulada nas próximas 3 horas em 4 classes e dois alertas:

| Nível do modelo (`nivel`) | Regra | `nivel_chuva` (app) |
|---|---|---|
| `alerta_chuva_forte` | P(Forte) ≥ 0,28 | `alerta` |
| `atencao_chuva_moderada_ou_forte` | P(Moderada) + P(Forte) ≥ 0,49 | `monitoramento` |
| `sem_alerta` | nenhum dos dois | `sem_alerta` |

## Regra de decisão implementada

| Chuva prevista (ML 3h) | Risco do bairro | Decisão (`codigo`) |
|---|---|---|
| `alerta` (forte) | `alto` | `alerta_alagamento` (ALERTA de alagamento) |
| `alerta` (forte) | `medio` | `atencao` (ATENÇÃO nas próximas 3h) |
| `alerta` (forte) | `baixo` / `sem_historico` | `aviso_chuva` (Aviso de chuva forte) |
| `monitoramento` (atenção) | `alto` | `atencao` (ATENÇÃO nas próximas 3h) |
| `monitoramento` (atenção) | `medio` / `baixo` / `sem_historico` | `monitorar` (Monitoramento 3h) |
| `sem_alerta` | qualquer | `sem_alerta` (Estável nas próximas 3h) |
| `sem_previsao` | qualquer | `sem_previsao` (Exibe apenas risco histórico) |

Bairros sem histórico continuam `sem_historico`; o sistema não inventa risco
histórico.

## Execução de ponta a ponta

```powershell
# 1. Coletar observações (preenche 48h automaticamente) e gerar previsão de 3h
src\backend\ml\.venv\Scripts\python.exe src\backend\ml\collect_inmet.py
src\backend\ml\.venv\Scripts\python.exe src\backend\ml\predict.py --saida src\backend\ml\outputs\previsao.json

# 2. Verificar alerta combinado para um bairro (ou --todos)
src\backend\ml\.venv\Scripts\python.exe src\backend\pipeline\verificar_alerta.py --bairro "Boa Viagem"

# 3. Sincronizar previsão de 3h com o Firestore (/previsoes/atual)
node scripts/sync-previsao.mjs            # dry-run
node scripts/sync-previsao.mjs --apply    # grava com GOOGLE_APPLICATION_CREDENTIALS
```
