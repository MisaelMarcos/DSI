# Testes ponta a ponta

Testes feitos em 02/12/2026 com o app rodando no navegador (Expo web, tela de 390 × 844), a API de previsão local (`uvicorn api:app --port 8000`) e o Firebase do projeto (Auth e Firestore). As capturas ficam em [`testes-e2e/`](testes-e2e/) e as respostas da API em [`testes-e2e/api_respostas.txt`](testes-e2e/api_respostas.txt).

Resultado: **21 testes em 3 fluxos, todos passaram**. A API também tem 83 testes automáticos (`pytest src/backend/ml/tests`), todos passando.

## Fluxo 1 — Acesso (abrir o app, login e cadastro)

| # | Teste | Esperado | Resultado | Evidência |
|---|---|---|---|---|
| T01 | Abrir o app com sessão salva | Vai direto para a Início | Passou | [e2e_01](testes-e2e/e2e_01_app_abre_logado.png) |
| T02 | Recarregar a página | Continua logado (sessão do Firebase Auth mantida) | Passou | [e2e_02](testes-e2e/e2e_02_sessao_mantida.png) |
| T03 | Abrir o app sem sessão | Mostra a tela de login | Passou | [e2e_03](testes-e2e/e2e_03_tela_login.png) |
| T04 | Clicar em Entrar com os campos vazios | Mostra "Preencha o e-mail e a senha." | Passou | [e2e_04](testes-e2e/e2e_04_login_campos_vazios.png) |
| T05 | Abrir `/tabs/home` sem login | Volta para o login | Passou | [e2e_05](testes-e2e/e2e_05_sem_login_rota_protegida.png) |
| T06 | Clicar em Criar minha conta com o formulário vazio | Mostra "Digite seu e-mail." | Passou | [e2e_06](testes-e2e/e2e_06_cadastro_validacao.png) |

## Fluxo 2 — Previsão (API → Firestore → app)

| # | Teste | Esperado | Resultado | Evidência |
|---|---|---|---|---|
| T07 | `GET /health` | HTTP 200, modelo carregado, calibração e dados ao vivo ativos | Passou | api_respostas.txt |
| T08 | `GET /prever/atual` | HTTP 200 com as probabilidades das 4 classes e as chances calibradas | Passou | api_respostas.txt |
| T09 | Início do app comparada com a API | O app mostra os mesmos valores da API: 17,9% de chuva, 3,2% moderada ou forte, 0,4% forte | Passou | [e2e_09](testes-e2e/e2e_09_app_igual_api.png) |
| T10 | `POST /prever` com dados incompletos | HTTP 422 listando os campos que faltam | Passou | api_respostas.txt |
| T11 | `POST /prever/simular` com `chuva_forte` | Classe Forte e alerta ativo; depois volta ao cenário real | Passou | api_respostas.txt |

## Fluxo 3 — Horários de alerta (CRUD no Firestore) e avisos

| # | Teste | Esperado | Resultado | Evidência |
|---|---|---|---|---|
| T12 | Criar o horário Noite | Aparece na lista | Passou | [crud_01](testes-e2e/crud_01_inicial.png), [crud_02](testes-e2e/crud_02_modal_novo.png), [crud_03](testes-e2e/crud_03_criado_noite.png) |
| T13 | Tentar repetir um horário | Períodos já criados ficam bloqueados e o app avisa | Passou | [crud_04](testes-e2e/crud_04_erro_repetido.png), [crud_04b](testes-e2e/crud_04_modal_sem_repetidos.png) |
| T14 | Intervalo com início igual ao fim | Mostra erro e não salva | Passou | [crud_05](testes-e2e/crud_05_erro_inicio_fim.png) |
| T15 | Listar os horários | Mostra todos os horários criados | Passou | [crud_06](testes-e2e/crud_06_lista.png) |
| T16 | Editar um horário | A lista mostra o novo horário | Passou | [crud_07](testes-e2e/crud_07_modal_editar.png), [crud_08](testes-e2e/crud_08_editado.png) |
| T17 | Desligar um horário | Continua na lista, marcado como desligado | Passou | [crud_09](testes-e2e/crud_09_desligado.png) |
| T18 | Persistência no Firestore | Os horários estão salvos na conta do usuário | Passou | [crud_10](testes-e2e/crud_10_firestore.png) |
| T19 | Excluir um horário | Pede confirmação e remove da lista | Passou | [crud_11](testes-e2e/crud_11_confirmar_exclusao.png), [crud_12](testes-e2e/crud_12_excluidos.png) |
| T20 | Simulador de chuva forte | Liga os dois avisos e dispara a notificação | Passou | [alerta_01](testes-e2e/alerta_01_chuva_forte.png) |
| T21 | Simulador com a notificação bloqueada no navegador | Mostra "Permissão necessária" em vez de falhar em silêncio | Passou | [alerta_03](testes-e2e/alerta_03_permissao_negada.png) |

## Bug encontrado e corrigido

No T20, o simulador ligava só um dos dois avisos: as duas chamadas seguidas de `alternarPreferencia` liam o mesmo estado antigo, e a segunda apagava a primeira. A correção (PR #4) passou a ler o estado atual da store com `useNotificacaoStore.getState()`, e o simulador agora usa o mesmo caminho dos botões da tela, que pede a permissão de notificação. Depois da correção, o T20 e o T21 foram refeitos e passaram.
