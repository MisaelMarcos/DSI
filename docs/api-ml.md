# API de previsão de chuva — modelo final (PSI3)

A API em `src/backend/ml/api.py` serve o **modelo final do projeto PSI3**:
Logistic Regression multinomial (StandardScaler + `class_weight="balanced"`,
`C = 0,01`), versão **1.0.0**, congelada em
`src/backend/ml/modelo_final/modelo_chuva.json` (cópia sem alterações de
`PSI3/ml/classification/modelo_final/`). Ela prevê a **chuva acumulada nas
próximas 3 horas** em 4 classes e dispara dois alertas.

| Classe | Chuva acumulada em t+1..t+3 |
|---|---|
| Sem chuva | < 0,2 mm |
| Fraca | 0,2 a 2,5 mm |
| Moderada | 2,5 a 10 mm |
| Forte | ≥ 10 mm |

| Alerta | Dispara quando | Limiar | No teste (2021) |
|---|---|---:|---|
| Chuva forte | P(Forte) ≥ limiar | 0,28 | 82% dos eventos detectados, 7,2 avisos falsos/semana |
| Chuva moderada ou forte | P(Moderada) + P(Forte) ≥ limiar | 0,49 | 87% dos eventos detectados, 5,6 avisos falsos/semana |

## Por que este modelo

Os testes do PSI3 (`ml/classification/results/`) compararam 9 classificadores.
Os de boosting têm o maior F1 macro (LightGBM 0,408 na validação), mas com overfitting forte
(gap treino × validação de 0,45) e detectam só 9–14% das chuvas fortes no teste. A
Logistic Regression não tem overfitting (gap 0,03), é a que melhor ordena o risco de
chuva forte (maior PR-AUC da classe Forte no teste, 0,25) e, com o limiar escolhido na
validação, é a recomendada em `limiar_forte/relatorio_limiar.md`. A auditoria de
vazamento (`results/auditoria/`) passou nas 8 verificações. O Extra Trees chega perto
(84% de recall e 6,2 avisos falsos/semana no alerta forte), mas é um ensemble de 300
árvores sem versão exportada; a LR cabe num JSON e roda só com numpy.

## Como subir

```powershell
cd src/backend/ml
py -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api:app --host 0.0.0.0 --port 8000
```

- Documentação interativa (Swagger): `http://localhost:8000/docs` · ReDoc: `/redoc`
- Docker: `docker compose --profile ml up --build` (serviço `ml-api`, porta 8000)
- Na subida, a API confere o `sha256` do modelo e recusa um JSON alterado.

## Endpoints

| Método | Rota | Para que serve | Erros |
|---|---|---|---|
| GET | `/health` | Status, versão e hash do modelo, se há calibração, buffer ao vivo e simulação ativa | — |
| GET | `/modelo` | Informações do modelo: classes, limiares, hiperparâmetros, período de treino, métricas por partição | 503 sem modelo |
| GET | `/modelo/features` | As 33 features em ordem, com descrição, unidade, faixa aceita, média do treino e peso na classe Forte | 503 |
| POST | `/prever` | Classifica a partir das **33 features** da hora t | 422 |
| POST | `/prever/lote` | Até 500 vetores de features numa chamada | 422 |
| POST | `/prever/observacoes` | Recebe **≥ 25 horas seguidas** de observações da estação, calcula as features como no PSI3 e prevê a última hora | 422 |
| GET | `/prever/atual?coletar=false` | Previsão para a hora mais recente do buffer `dados/clima/observacoes_inmet_a301.csv` (com `coletar=true`, busca INMET/Open-Meteo antes) | 422 buffer com lacuna, 503 sem dados |
| POST | `/prever/simular` | `{"cenario": "real" \| "monitoramento" \| "chuva_forte"}`: liga/desliga cenários de teste dos gatilhos do app | 422 |
| GET | `/alertas/atual` | Só o nível de alerta da cidade agora | 422/503 |
| GET | `/alertas/bairros?nivel_risco=alto` | Alerta combinado (chuva prevista × risco histórico) para os 94 bairros, opcionalmente filtrado | 422/503 |
| GET | `/alertas/bairros/{bairro}` | Alerta combinado de um bairro (nome com ou sem acento, ou slug) | 404 bairro inexistente |
| GET | `/observacoes/recentes?horas=25` | Últimas horas do buffer ao vivo, quantas horas seguidas há e se já dá para prever | 404 sem buffer, 422 |

O alerta por bairro usa a mesma matriz de `src/backend/pipeline/verificar_alerta.py`
e `src/lib/risco.ts` (ver `docs/plano-integracao-ml.md`).

## Entrada validada

`POST /prever` — `{"features": {...}}` com **exatamente** as 33 features
(lista e faixas em `GET /modelo/features`). Além de tipo e faixa de cada campo,
a API recusa (422):

- feature ausente ou campo desconhecido;
- `NaN`/infinito;
- `hora_sin² + hora_cos²` (ou do mês) diferente de 1;
- `orvalho_depressao` diferente de `temp_c − temp_orvalho_c` (tolerância 0,5);
- acumulados incoerentes (`chuva_1h` ou `chuva_max_3h` > `chuva_3h`; `3h ≤ 6h ≤ 12h ≤ 24h`);
- `estacao_chuvosa` que não confere com o mês de `mes_sin/mes_cos`.

`POST /prever/observacoes` — `{"observacoes": [...]}` com 25 a 744 horas:

```json
{
  "datetime": "2021-11-12T03:00:00+00:00",
  "precip_mm": 0.0, "pressao_mb": 1011.2, "temp_c": 24.6,
  "temp_orvalho_c": 23.6, "umid_pct": 94.0,
  "pressao_max_mb": 1011.2, "pressao_min_mb": 1010.9,
  "temp_max_c": 24.8, "temp_min_c": 24.5,
  "orvalho_max_c": 23.7, "orvalho_min_c": 23.4,
  "umid_max_pct": 95.0, "umid_min_pct": 93.0
}
```

- `datetime` com fuso e em hora cheia; sem horários repetidos; as **últimas 25 horas seguidas**;
- `precip_mm`, `pressao_mb`, `temp_c`, `temp_orvalho_c` e `umid_pct` obrigatórios, mas aceitam `null` (sensor sem leitura → forward-fill, como no PSI3);
- máx./mín. da hora são opcionais; `máx ≥ mín`;
- faixas físicas: pressão 950–1050 mB, temperatura 5–50 °C, orvalho 0–40 °C, umidade 0–100 %, chuva 0–200 mm/h.

## Saída estruturada

Todas as previsões (`/prever`, `/prever/observacoes`, `/prever/atual`, `/prever/simular`) devolvem:

```json
{
  "gerado_em": "2026-12-01T13:45:40+00:00",
  "horizonte_h": 3,
  "probabilidades": {"sem_chuva": 0.0864, "fraca": 0.3111, "moderada": 0.3799, "forte": 0.2226},
  "classe_mais_provavel": "Moderada",
  "prob_chuva": 0.9136,
  "prob_moderada_ou_forte": 0.6025,
  "prob_forte": 0.2226,
  "chances_estimadas": {"chuva": 0.536, "moderada_ou_forte": 0.1102, "forte": 0.0144},
  "alertas": {
    "chuva_forte": {"ativo": false, "probabilidade": 0.2226, "limiar": 0.28, "descricao": "Forte (>= 10 mm em 3h)"},
    "chuva_moderada_ou_forte": {"ativo": true, "probabilidade": 0.6025, "limiar": 0.49, "descricao": "Moderada ou Forte (>= 2,5 mm em 3h)"}
  },
  "nivel": "atencao_chuva_moderada_ou_forte",
  "nivel_chuva": "monitoramento",
  "mensagem": "Atenção: risco de chuva moderada ou forte (>= 2,5 mm) nas próximas 3 horas",
  "recomendacao": "Atenção: chance de chuva moderada ou forte nas próximas 3 horas. ...",
  "modelo": {"nome": "LogisticRegression multinomial", "versao": "1.0.0"},
  "simulado": false,
  "referencia_utc": "2021-11-12T03:00:00+00:00",
  "observacao": {"datetime_utc": "...", "datetime_local": "...", "fonte": "INMET A301", "chuva_1h_mm": 0.0, "chuva_3h_mm": 0.0, "chuva_24h_mm": 6.6, "temp_c": 24.6, "umid_pct": 94.0, "pressao_mb": 1011.2},
  "features": {"chuva_1h": 0.0, "...": "as 33 usadas"},
  "avisos": []
}
```

(Este é o exemplo oficial do PSI3, `exemplo_saida.json`, reproduzido pela API.)

- `nivel` segue o PSI3: `alerta_chuva_forte` > `atencao_chuva_moderada_ou_forte` > `sem_alerta`.
- `nivel_chuva` é o mesmo nível no vocabulário do app (`alerta` / `monitoramento` / `sem_alerta`).
- `observacao`, `features` e `referencia_utc` só aparecem quando a previsão parte de observações.
- `avisos` explica qualquer ajuste feito na entrada (leitura fora da faixa, máx./mín. ausentes, cenário simulado).
- Erros: `{"detail": ...}` com 404, 422 ou 503.

### `probabilidades` × `chances_estimadas`

O modelo foi treinado com `class_weight="balanced"` para não deixar passar chuva forte.
O efeito colateral é que as probabilidades saem bem acima da frequência real: em
2018–2021, a média de P(Forte) é 13,5% para 1,4% de horas com chuva forte. **Os
alertas usam as probabilidades brutas** (os limiares 0,28 e 0,49 foram escolhidos
nessa escala), mas elas não devem ser mostradas como "% de chance".

`chances_estimadas` traz a frequência observada, no ano de validação do PSI3 (2020),
para cada score (regressão isotônica, `modelo_final/calibracao.json`, gerado por
`gerar_calibracao.py`). Conferido em 2021, ano nunca usado: chance média de chuva
forte estimada 2,1% contra 1,9% observada (o score bruto dava 18,1%); o erro
quadrático (Brier) cai de 0,061 para 0,016. O app mostra essas chances. Se o arquivo
de calibração não existir, `chances_estimadas` vem `null` e o app usa as brutas.

## Diferenças em relação ao `prever.py` do PSI3

- Features calculadas por `preparacao.py`, porte de `ml/data.py` + `ml/features.py`.
  Conferido na base inteira do PSI3 (33.370 horas): diferença 0 nas 33 features e nas
  probabilidades; em 300 horas sorteadas, `prever_de_observacoes` dá o mesmo nível e
  recusa os mesmos casos.
- Amplitudes (`amp_*`) sem máx./mín. da hora (ex.: hora preenchida pelo Open-Meteo):
  o PSI3 usa 0, que padronizado vira um valor extremo (z ≈ −2,0 na pressão). Aqui entra
  a média do treino (contribuição zero) e um aviso na resposta.
- Leituras fora das faixas físicas viram ausentes antes do forward-fill (com aviso).

## Testes

```powershell
cd src/backend/ml
.\.venv\Scripts\python.exe -m pytest -q                 # 83 testes (modelo, validação, serviço, HTTP)
.\.venv\Scripts\python.exe testar_requisicoes.py        # 20 requisições contra a API no ar
```

- `tests/test_inferencia.py`: hash, exemplo oficial do PSI3, limiares, lacunas, imputação.
- `tests/test_schemas.py`: casos válidos e inválidos de cada entrada.
- `tests/test_servico.py`: regras dos endpoints sem HTTP.
- `tests/test_api.py`: 23 testes HTTP com `TestClient` (12 válidos, 11 inválidos).
- `testar_requisicoes.py`: 12 requisições válidas e 8 inválidas contra o servidor real;
  salva `outputs/relatorio_requisicoes.md`.
