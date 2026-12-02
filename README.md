# Alerta Chuva Recife (DSI)

Aplicativo React Native + Expo que avisa quando vai chover forte e qual a
chance de alagamento no seu bairro do Recife. A previsão vem do modelo final
do projeto de PISI 3 ([PSI3](https://github.com/MisaelMarcos/PSI3)), servido
por uma API FastAPI, e o risco de cada um dos 94 bairros vem de um pipeline
de notícias e dados públicos sincronizado com o Firebase.

| Entrada | Início | Alertas | Alerta simulado |
|:---:|:---:|:---:|:---:|
| <img src="docs/prints/00_login.png" width="190"> | <img src="docs/prints/04_inicio_bairro_risco_alto.png" width="190"> | <img src="docs/prints/05_alertas_configuracao.png" width="190"> | <img src="docs/prints/07_alerta_chuva_forte_simulado.png" width="190"> |

Todas as telas em [`docs/prints/`](docs/prints/).
Os testes ponta a ponta (21 testes em 3 fluxos, com prints) estão em [`docs/testes-e2e.md`](docs/testes-e2e.md).

**O que o app faz**

- Login e cadastro com Firebase Auth, escolhendo o bairro pela busca ou GPS.
- Previsão de chuva para as próximas 3 h, com chance calibrada.
- Chance de alagamento do bairro, combinando previsão e histórico.
- Bairros favoritos como atalhos na tela inicial.
- Avisos de chuva forte e de alagamento, com horários de alerta configuráveis
  (criar, listar, editar e excluir).
- Simulador de chuva moderada/forte para testar o disparo dos alertas.

**Rodar rápido na web** (dois terminais):

```powershell
cd src/backend/ml; py -m venv .venv; .venv\Scripts\activate
pip install -r requirements.txt; python collect_inmet.py
python -m uvicorn api:app --port 8000
```

```powershell
npm install
npm run web
```

Abra http://localhost:8081, crie uma conta e escolha o bairro. Para o celular,
veja o checklist abaixo.

## Checklist de execução

### 0. Obter o código (se ainda não tiver)

```powershell
git clone https://github.com/MisaelMarcos/DSI.git
cd DSI
```

### 1. Rodar o app (Docker)

Pré-requisitos: Node.js 18+ (para o `npm`), Docker Desktop aberto, Docker
Compose, Expo Go no Android e celular na mesma rede Wi-Fi do computador.

```powershell
npm run docker
```

Escaneie o QR Code com o Expo Go. Se o IP detectado estiver errado:

```powershell
npm run docker -- -HostIp 192.168.1.100
```

Para rodar fora do Docker:

```powershell
npm install
npx expo start --host lan
```

As notificações de alerta são locais: aparecem no Expo Go, em builds nativas
e no navegador (`Notification` da web). Push remoto, com o app fechado, exige
uma development build.

### 2. Rodar o pipeline (opcional)

Pré-requisitos: Python 3.10+ (testado com 3.14) e internet para os coletores.

```powershell
cd src/backend/pipeline
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
py coletar_noticias.py
py coletar_inmet.py
py coletar_defesacivil.py
py enriquecer_artigos.py
py extrair_bairros.py
py enriquecer_geo.py
py score_risco.py
py resumo.py
py gerar_relatorio.py
py gerar_lista_bairros.py
```

Os arquivos brutos (`bruto_*.jsonl` e `corpos.jsonl`) não são versionados.
Em um clone novo, rode os coletores antes de `extrair_bairros.py`.

### 2.1 Rodar o modelo de chuva (opcional)

O módulo de ML usa a chuva observada do INMET A301 e features atmosféricas
do Open-Meteo. O modelo final do PSI3 já vem congelado em
`modelo_final/modelo_chuva.json` (com hash conferido na carga), então não é
preciso treinar nada.

```powershell
cd src/backend/ml
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Para coletar a observação atual e gerar uma previsão:

```powershell
python collect_inmet.py
python predict.py
```

Para subir a API:

```powershell
python -m uvicorn api:app --host 0.0.0.0 --port 8000
```

Detalhes de alvos, métricas, limiares e contrato da API em
`src/backend/ml/README.md` e `docs/api-ml.md`. O app consome a previsão em
`src/services/previsao.ts`: lê `/previsoes/atual` no Firestore e, se o
documento não existir, chama `GET /prever/atual` na API (`localhost:8000` na
web, o IP da LAN no Expo Go ou `EXPO_PUBLIC_ML_API_URL`). Para publicar a
previsão no Firestore: `npm run sync:previsao:apply`.

### 3. Sincronizar com o Firestore (opcional)

Pré-requisitos: Node.js 18+ e uma service account do Firebase Admin.

1. No Firebase Console, abra **Project settings → Service accounts →
   Firebase Admin SDK** e clique em **Generate new private key**.
2. Salve o JSON **fora do repositório**, por exemplo em
   `%USERPROFILE%\.secrets\dsi-ufrpe-58db3-admin.json`.
3. Na raiz do projeto, execute:

```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS = "$env:USERPROFILE\.secrets\dsi-ufrpe-58db3-admin.json"
node scripts/sync-firebase.mjs
node scripts/sync-firebase.mjs --apply
```

O primeiro comando é um dry-run; o segundo grava **94 documentos em `scores`
e 94 em `bairros`**. Nunca commite o JSON da service account.

### 4. Firebase e regras

O app usa o projeto `dsi-ufrpe-58db3` com Auth (Email/senha) e Firestore.
A configuração está em `src/lib/firebase.ts`. Para usar outro projeto, ajuste
essa configuração e publique as regras (`firestore.rules`) no Console ou com
o Firebase CLI autenticado:

```powershell
firebase deploy --only firestore:rules
```

No projeto já configurado, as regras e os dados de `scores`/`bairros` já estão
publicados.

## Tecnologias utilizadas

- **React Native**: criação das telas e dos elementos nativos do aplicativo.
- **Expo**: execução e desenvolvimento do aplicativo sem precisar gerar os
  projetos nativos manualmente.
- **Expo Router**: navegação baseada na estrutura de arquivos dentro de
  `src/app`.
- **TypeScript**: tipagem dos componentes, propriedades e estado.
- **Zustand**: armazenamento global dos dados de usuário e senha.
- **expo-linear-gradient**: gradientes visuais (dependência mantida).
- **Firebase (Auth + Firestore)**: login/cadastro por email/senha e dados do
  app no Firestore (`users`, `scores` e `bairros`). Configuração em
  `src/lib/firebase.ts`; pacote `firebase` instalado.
- **expo-notifications**: notificações locais de chuva forte e risco de
  alagamento (na web, a API `Notification` do navegador).
- **Docker**: ambiente padronizado para executar o servidor do Expo.
- **Python + FastAPI**: API local (`src/backend/ml/`) que serve o modelo
  final do PSI3 (Logistic Regression, previsão de chuva em 3 h em 4 classes).
- **INMET A301 + Open-Meteo**: chuva observada e features atmosféricas
  históricas/atuais para o modelo de previsão.

## Estrutura do projeto

```text
.
├── src/
│   ├── app/
│   │   ├── _layout.tsx       # Configuração geral das rotas
│   │   ├── index.tsx         # Redireciona p/ /tabs/home ou /login
│   │   ├── login.tsx         # Tela de login, rota /login (Firebase Auth)
│   │   ├── signup.tsx        # Cadastro com bairro e GPS, rota /signup
│   │   └── tabs/
│   │       ├── _layout.tsx   # Abas Início e Alertas
│   │       ├── home.tsx      # Previsão de 3 h e chance de alagamento
│   │       └── alertas.tsx   # Bairro, avisos, horários e simulador
│   ├── components/
│   │   ├── botao-localizacao.tsx  # "Usar minha localização"
│   │   ├── button.tsx             # Botão reutilizável (prop loading)
│   │   ├── chips-favoritos.tsx    # Atalhos de bairros favoritos
│   │   ├── horarios-alerta.tsx    # CRUD dos horários de alerta
│   │   ├── input.tsx              # Input e InputSenha
│   │   ├── logo-placeholder.tsx   # Logo oficial (src/assets/logo.png)
│   │   ├── mensagem-inline.tsx    # Mensagens de erro/aviso/info
│   │   └── seletor-bairro-modal.tsx # Busca entre os 94 bairros
│   ├── contexts/
│   │   ├── authContext.tsx   # Store global do Zustand (campos dos formulários)
│   │   └── sessionContext.tsx # Sessão do Firebase: restaura login salvo, `logout`
│   ├── hooks/
│   │   ├── useBairroUsuario.ts      # Bairro do perfil e favoritos
│   │   ├── useJanelasAlerta.ts      # Horários de alerta do usuário
│   │   ├── useLocalizacaoBairro.ts  # GPS → bairro mais próximo
│   │   ├── useNotificacoesAlerta.ts # Preferências e disparo dos avisos
│   │   ├── usePrevisaoChuva.ts      # Previsão de 3 h e simulação
│   │   ├── useScoreBairro.ts        # scores/{slug} de um bairro
│   │   └── useScoresBairros.ts      # scores de vários bairros
│   ├── lib/
│   │   ├── bairros.ts        # Normalização, slug e bairro mais próximo
│   │   ├── favoritos.ts      # Limite e regras dos favoritos
│   │   ├── firebase.ts       # init do Firebase; exporta `auth` e `db`
│   │   ├── firebase-errors.ts # Códigos auth/* → mensagens amigáveis PT-BR
│   │   ├── janelas-alerta.ts # Regras dos horários de alerta
│   │   └── risco.ts          # Níveis, cores e textos do risco
│   ├── services/
│   │   ├── janelas-alerta.ts # Horários no Firestore + cache local
│   │   ├── notificacoes.ts   # Notificações locais (expo-notifications)
│   │   ├── previsao.ts       # /previsoes/atual e API /prever/*
│   │   └── scores.ts         # Leitura tipada de scores/{slug}
│   ├── data/
│   │   ├── bairros.ts             # 94 bairros oficiais (gerado pelo pipeline)
│   │   └── bairros-coordenadas.ts # Centro de cada bairro (GPS)
│   ├── backend/
│   │   ├── types.ts, auth.*.ts # Contratos de auth (registro)
│   │   ├── README.md         # Guia para o time de backend
│   │   ├── pipeline/         # Coleta de dados de alagamento (Python)
│   │   └── ml/               # Modelo final do PSI3 + API FastAPI
│   ├── theme.ts              # Tokens de cor/raio/espaçamento
│   └── assets/               # img1, img2 e logo.png usadas nas telas
├── dados/
│   └── clima/                # CSV do INMET, features Open-Meteo e README
├── docs/
│   ├── api-ml.md             # Endpoints da API de previsão
│   ├── bairros-risco.md      # Relatório de risco por bairro (gerado)
│   ├── design-referencias.md # Guia de design travado com o time
│   ├── documento-projeto.md  # Documento do projeto
│   ├── ml-resultados.md      # Métricas do primeiro modelo (registro)
│   └── plano-integracao-ml.md # Plano de integração do ML
├── scripts/
│   ├── firebase-smoke.mjs   # Teste rápido de Auth + Firestore
│   ├── start-docker.ps1     # Detecta o IP e inicia o Docker (-Fresh, -HostIp)
│   ├── sync-firebase.mjs    # Envia bairros/scores para o Firestore (Admin REST)
│   └── sync-previsao.mjs    # Publica a previsão em /previsoes/atual
├── firestore.rules           # Regras do Firestore (users, scores, previsoes…)
├── metro.config.js           # Metro + watcher.healthCheck p/ Docker Windows
├── Dockerfile                # Imagem de desenvolvimento
├── docker-compose.yml        # Serviço do Expo
├── app.json                  # Configuração do Expo
├── package.json              # Dependências e scripts npm
└── tsconfig.json             # Configuração do TypeScript
```

## Como o código funciona

### `src/app/_layout.tsx`

Esse arquivo é o layout raiz do Expo Router. O componente `Stack` registra as
telas encontradas em `src/app` em uma pilha de navegação.

```tsx
<Stack screenOptions={{ headerShown: false }} />
```

`headerShown: false` remove o cabeçalho padrão do Expo Router. As telas ficam
responsáveis pelo próprio conteúdo visual.

### `src/app/index.tsx`: redirecionamento inicial

A rota `/` redireciona para `/tabs/home` quando há sessão restaurada ou para
`/login` quando não há. A landing page antiga foi removida; as abas Início e
Alertas ficam em `src/app/tabs/`.

### `src/app/login.tsx`: tela de login

Esse arquivo representa a rota `/login`.

```tsx
const [inputUsuarioLogin, setUsuarioLogin] = useState("");
const [inputSenhaLogin, setSenhaLogin] = useState("");
const [hasError, setHasError] = useState(false);
```

Os valores são locais ao React. Ao tocar em **Entrar**, `handleSignIn`
autentica no Firebase (`signInWithEmailAndPassword` de `firebase/auth`,
instância `auth` de `@/lib/firebase`):

1. Com algum campo vazio, a tela exibe o alerta `Preencha todos os campos!`.
2. Com email/senha inválidos, exibe `Usuário ou senha inválidos.`
   (mensagem genérica de propósito, sem expor o motivo).
3. Com credenciais válidas, exibe o alerta de sucesso e
   `router.replace("/tabs/home")`.

Em qualquer falha, `hasError` vira `true` e os campos recebem
`error={hasError}`, mostrando a borda vermelha. Ao digitar, o erro limpa.

O link `Cadastre-se` navega para `/signup`.

### Autenticação (Firebase)

Login e cadastro usam o Firebase Authentication (email/senha), projeto
`dsi-ufrpe-58db3`. A config hoje está hardcoded em `src/lib/firebase.ts`
(migração para `.env` com `EXPO_PUBLIC_*` prevista; template em
`.env.example`). É preciso que o provedor **Email/senha** esteja ativo no
Firebase Console (Authentication → Método de login).

### `src/app/signup.tsx`: tela de cadastro

Esse arquivo representa a rota `/signup`.

#### Estado do cadastro

Os valores de usuário e senha são obtidos da store global:

```tsx
const { usuario, senha, setUsuarioLogin, setSenhaLogin } = useAuthStore();
```

Isso permite que esses valores sejam acessados por outros arquivos que também
utilizem `useAuthStore`. O campo de confirmação permanece como estado local,
pois ele serve apenas para validar o cadastro atual:

```tsx
const [inputConfirmarSenhaLogin, setConfirmarSenhaLogin] = useState("");
```

#### Campo de email

```tsx
<Input
  placeholder="Email"
  autoCapitalize="none"
  keyboardType="email-address"
  error={hasError}
  onChangeText={(text: string) => {
    setUsuarioLogin(text);
    setHasError(false);
  }}
/>
```

Cada texto digitado chama o setter da store e atualiza `usuario` globalmente.
`keyboardType="email-address"` exibe o teclado com `@`; `autoCapitalize="none"`
evita maiúscula inicial que invalidaria o email.

#### Campo de senha

```tsx
<Input
  placeholder="Senha"
  secureTextEntry
  onChangeText={setSenhaLogin}
/>
```

O campo oculta a senha e salva o valor global em `senha`.

#### Campo `Confirmar senha`

```tsx
<Input
  placeholder="Confirmar senha"
  secureTextEntry
  onChangeText={setConfirmarSenhaLogin}
/>
```

Esse valor não é salvo na store. Ele é comparado com `senha` somente quando o
botão de cadastro é pressionado.

#### Botão `Cadastrar`

```tsx
<Button label="Cadastrar" onPress={handleSignUp} />
```

A função `handleSignUp` (assíncrona) verifica:

1. Se o email não está vazio.
2. Se a senha não está vazia.
3. Se a confirmação de senha não está vazia.
4. Se `senha` e `inputConfirmarSenhaLogin` são iguais.

Se qualquer validação local falhar, `hasError` vira `true` (bordas vermelhas
nos campos via `error={hasError}`) e um alerta de erro é exibido. Passando,
chama `createUserWithEmailAndPassword(auth, ...)`; erros do Firebase são
traduzidos por `getFriendlyAuthErrorMessage` (`src/lib/firebase-errors.ts`):

- `auth/weak-password` → `Senha fraca: use pelo menos 6 caracteres.`
- `auth/email-already-in-use` → `Este email já está cadastrado. Tente entrar.`
- `auth/invalid-email` → `Digite um email válido.`
- `auth/network-request-failed` → `Sem conexão. Verifique a internet e tente de novo.`

Com sucesso, o aplicativo mostra o alerta `Usuário cadastrado com sucesso!`
e, após o toque em `OK`, o guard de sessão leva para `/tabs/home`.

#### Link `Entre aqui`

```tsx
<Link href="/login" style={styles.footerLink}>
  Entre aqui
</Link>
```

Esse link retorna para a tela de login.

### `src/app/tabs/home.tsx`: dashboard

Essa é a rota `/tabs/home`, acessada após login ou cadastro válido. O app lê
o bairro do perfil em `users/{uid}`, a previsão em `usePrevisaoChuva` e o
risco em `scores/{slug}` (Firestore) e mostra:

- o bairro atual e os atalhos de bairros favoritos (`ChipsFavoritos`, até 3);
- **Previsão para as próximas 3h**: chance calibrada de chuva, estado do
  tempo e os cards *Moderada ou forte*, *Chuva forte* e *Última hora*;
- **Chance de alagamento** no bairro: percentual com barra de nível, rótulo
  e histórico local, além da chance caso chova moderado ou forte;
- puxar a tela para baixo recarrega a previsão;
- `Sair da conta`, que chama `logout()` de `useSession`.

As porcentagens exibidas são as chances calibradas (`chance*` em
`src/services/previsao.ts`), e não os scores brutos do modelo. Bairros sem
ocorrências aparecem como **sem histórico**, sem um nível de risco inventado.

### `src/app/tabs/alertas.tsx`: bairro e preferências

Essa é a rota `/tabs/alertas`. A tela carrega o bairro salvo em `users/{uid}`,
permite trocar por um dos 94 bairros oficiais e mostra o risco histórico do
bairro selecionado via `useScoreBairro` (`scores/{slug}`).

Os interruptores **Chuvas fortes** e **Risco de alagamento** ficam salvos no
`AsyncStorage` (`@AlertaChuva:{uid}:chuva` e `@AlertaChuva:{uid}:desastre`).
Com eles ligados, `useNotificacoesAlerta` vigia a previsão e dispara uma
notificação local quando o modelo entra em alerta: chuva forte e risco de
alagamento no bairro principal, e risco de alagamento nos bairros favoritos.

#### Horários de alerta

O bloco `HorariosAlerta` (`src/components/horarios-alerta.tsx`) define em
quais horários os avisos podem tocar. É um CRUD completo:

- **criar**: escolher Madrugada (00:00–06:00), Manhã (06:00–12:00), Tarde
  (12:00–18:00), Noite (18:00–00:00) ou um horário customizado `HH:MM`;
- **listar**: os horários aparecem ordenados pelo início;
- **editar**: trocar o tipo ou o intervalo e ligar/desligar cada horário;
- **excluir**: remover o horário da lista.

As regras ficam em `src/lib/janelas-alerta.ts`: no máximo 8 horários, cada
período fixo só uma vez, formato `HH:MM` válido e início diferente do fim.
Intervalos que passam da meia-noite (ex.: 22:00–02:00) são aceitos. A lista é
gravada em `users/{uid}.janelasAlerta` no Firestore (validada por
`janelasValidas` em `firestore.rules`) e em cache no `AsyncStorage`
(`@AlertaChuva:{uid}:janelas`), pelo hook `useJanelasAlerta` e por
`src/services/janelas-alerta.ts`. Sem nenhum horário cadastrado, os avisos
valem o dia todo; com horários, só tocam dentro de um horário ativo. As
simulações abaixo tocam em qualquer horário, para facilitar o teste.

#### Simular gatilho de alerta

Os botões **Tempo real**, **Chuva moderada** e **Chuva forte** chamam
`POST /prever/simular` na API e mostram como o app reage a cada cenário. Se
nenhum aviso estiver ligado, ambos são ativados para o teste. O último disparo
aparece logo abaixo.

### `src/components/input.tsx`: componente `Input`

Esse componente encapsula o `TextInput` do React Native para que os campos
tenham o mesmo estilo em todas as telas.

```tsx
type InputProps = TextInputProps & {
  // Quando true, a borda fica vermelha (ex.: erro de validação).
  error?: boolean;
};

export function Input({ error, style, ...rest }: InputProps) {
  return <TextInput style={[styles.input, error && styles.error, style]} {...rest} />;
}
```

`TextInputProps` permite receber propriedades nativas como `placeholder`,
`secureTextEntry` e `onChangeText`. O operador `{...rest}` repassa essas
propriedades ao `TextInput`. A prop `error` alterna para o estilo de borda
vermelha (`#EF4444`).

O estilo aplicado define largura total, altura de `48`, borda, raio dos cantos,
tamanho da fonte e espaçamento interno.

### `src/components/button.tsx`: componente `Button`

Esse componente encapsula o `TouchableOpacity` para padronizar os botões.

```tsx
type ButtonProps = TouchableOpacityProps & {
  label: string;
  // "primary" (padrão): fundo azul, texto branco. "white": fundo branco, texto azul.
  variant?: "primary" | "white";
};
```

O botão aceita todas as propriedades de `TouchableOpacity`, exige `label`
(texto exibido) e aceita `variant` opcional. Sem `variant`, o estilo é o
azul original — por isso login, cadastro e home não mudaram.

```tsx
<TouchableOpacity style={styles.container} activeOpacity={0.7} {...rest}>
  <Text style={styles.label}>{label}</Text>
</TouchableOpacity>
```

`activeOpacity={0.7}` reduz a opacidade durante o toque para dar retorno
visual. A propriedade `onPress` recebida por `{...rest}` define o que acontece
quando o botão é pressionado.

Atualmente os botões usados são:

- **Entrar**: chama `handleSignIn` da tela de login.
- **Cadastrar**: chama `handleSignUp` da tela de cadastro.
- **Selecionar bairro** (Alertas): abre o modal com os 94 bairros oficiais.
- **Sair** (Início): encerra a sessão (`logout`) e volta ao login.

### Login persistente: `sessionContext.tsx` e `_layout.tsx`

O Firebase restaura o usuário a partir do disco sem rede, então o app abre
logado mesmo offline. A sessão só termina com `logout()`, ao revogar o
usuário no console ou ao limpar os dados do app.

### `src/contexts/authContext.tsx`: store Zustand

Esse arquivo cria a store global de autenticação:

```tsx
type AuthState = {
  usuario: string;
  senha: string;
  setUsuarioLogin: (texto: string) => void;
  setSenhaLogin: (texto: string) => void;
};
```

A store possui:

- `usuario`: nome de usuário armazenado.
- `senha`: senha armazenada.
- `setUsuarioLogin`: atualiza `usuario`.
- `setSenhaLogin`: atualiza `senha`.

Dentro de componentes React, os dados podem ser acessados assim:

```tsx
const { usuario, senha } = useAuthStore();
```

Em um arquivo que não é componente, é possível ler o estado atual assim:

```tsx
const { usuario, senha } = useAuthStore.getState();
```

Essa store mantém os valores enquanto a aplicação está aberta, mas não salva
os dados permanentemente no dispositivo.

### `src/lib/`: Firebase + erros amigáveis

- `firebase.ts`: inicializa o app (`initializeApp`) e exporta `auth`
  (`getAuth`) e `db` (`getFirestore`). Config hardcoded por decisão atual;
  migração para `.env` (`EXPO_PUBLIC_*`, template em `.env.example`) prevista.
- `firebase-errors.ts`: `getFriendlyAuthErrorMessage(error)` traduz códigos
  `auth/*` para PT-BR, para os Alerts nunca exibirem o texto cru do SDK.

O arquivo antigo `database/conexão.ts` (com acento no nome) foi removido;
os imports usam o alias `@/lib/...`.

### `src/backend/`: contratos (uso futuro)

Pasta com os contratos originais de auth. As telas hoje chamam o Firebase
direto via `src/lib/`; estes arquivos ficam para evoluções (ex.: camada de
persistência no Firestore):

- `types.ts`: `UserCredentials`, `RegisterInput`, `AuthResult`, `UserRecord`.
- `auth.repository.ts`: interface `AuthRepository` (`login`, `register`,
  `logout`).
- `auth.service.ts`: service legado de validação local (não usado pelas telas).
- `firebase.config.template.ts`: objeto de config vazio (referência).
- `README.md`: schema sugerido da coleção `users`
  (`username` único, `passwordHash` nunca em texto puro, `createdAt`).

### `src/backend/pipeline/`: dados de alagamento (Python)

Coleta e consolida ocorrências de alagamento em Recife para gerar o score de
risco por bairro usado no alerta (chuva prevista alta + bairro propenso →
alerta). A base fica em CSV local (`pipeline/data/`) e é sincronizada com o
Firestore por `scripts/sync-firebase.mjs`; o app lê `scores` e `bairros`.

Scripts (rodar na ordem, ver `src/backend/pipeline/README.md`):

- `coletar_noticias.py`: Google News RSS + GDELT + Bing News → `bruto_noticias.jsonl`
- `coletar_inmet.py`: avisos INMET via Google News → `bruto_inmet.jsonl`
- `coletar_defesacivil.py`: Defesa Civil PE (RSS + site) → `bruto_defesacivil.jsonl`
- `enriquecer_artigos.py`: baixa o corpo das matérias (decodifica links do
  Google News) → `corpos.jsonl`
- `extrair_bairros.py`: unifica tudo e identifica o bairro por match com a
  lista oficial de 94 bairros (`data/bairros_recife.csv`) → `ocorrencias.csv`.
  O bairro "Recife" só é marcado quando o texto fala "Recife Antigo", para não
  confundir com a cidade.
- `enriquecer_geo.py`: geocodifica bairros (Nominatim) e busca elevação
  (Open-Meteo) → `bairros_geo.csv`
- `score_risco.py`: frequência ponderada (fonte oficial 2×, recência) +
  elevação invertida → `score_bairro.csv` (score 0–100, nível
  baixo/médio/alto e `sem_historico` para bairros sem ocorrências)
- `resumo.py`: ranking de bairros, contagens por fonte e ano
- `gerar_relatorio.py`: gera `docs/bairros-risco.md` (tabela, fontes, método)
- `gerar_lista_bairros.py`: gera `src/data/bairros.ts` a partir do CSV oficial

Sync com o Firestore (service account fora do repo; passo a passo no
checklist acima):

```powershell
$env:GOOGLE_APPLICATION_CREDENTIALS = "$env:USERPROFILE\.secrets\dsi-ufrpe-58db3-admin.json"
node scripts/sync-firebase.mjs            # dry-run
node scripts/sync-firebase.mjs --apply    # grava /bairros e /scores
```

O `--apply` grava 94 documentos em `scores` e 94 em `bairros`.

Métrica de alerta prevista: usuário cadastra endereço → bairro pelo centróide
mais próximo em `bairros_geo.csv` → se o ML prever chuva ≥ limiar e o
`score_risco` for alto, o app envia alerta de alagamento. O modelo de chuva
(`src/backend/ml/`, CLI + API) está integrado ao app pela previsão em
`/previsoes/atual` e pela API local; ver `docs/api-ml.md`.

Setup: `cd src/backend/pipeline && py -m venv .venv && .venv\Scripts\activate && pip install -r requirements.txt`.

### `src/backend/ml/`: previsão de chuva (Python)

Serve o **modelo final do PSI3** (Logistic Regression multinomial v1.0.0,
congelada em `modelo_final/modelo_chuva.json`): chuva acumulada nas próximas
3 horas em 4 classes (Sem chuva, Fraca, Moderada, Forte) e dois alertas
(chuva forte, P(Forte) ≥ 0,28; moderada ou forte, P(Mod)+P(Forte) ≥ 0,49).

- `preparacao.py` e `inferencia.py`: features e previsão idênticas às do PSI3
  (conferido na base inteira), só com numpy/pandas.
- `schemas.py`, `servico.py`, `api.py`: entrada validada, saída estruturada e
  endpoints de previsão, informações do modelo, alertas por bairro e dados.
- `predict.py`: CLI com o mesmo JSON de `GET /prever/atual`.
- `collect_inmet.py`: coleta INMET A301 (com máx./mín. da hora) e usa
  Open-Meteo como backfill/fallback.
- `gerar_calibracao.py`: chances calibradas que o app exibe.
- `testar_requisicoes.py` e `tests/`: requisições de teste e casos inválidos.

Documentação dos endpoints: `docs/api-ml.md`. Os arquivos do primeiro modelo
(Random Forest + KMeans: `train.py`, `modeling.py`, `metrics.py`,
`features.py`, `data.py` e `docs/ml-resultados.md`) ficaram como registro e
não são mais usados pela API.

### `src/theme.ts`, logo e `metro.config.js`

- `src/theme.ts`: tokens travados (`background`, `primary #3366FF`, raios,
  espaçamentos). Ver `docs/design-referencias.md`.
- `src/components/logo-placeholder.tsx`: exibe `src/assets/logo.png`
  (copiada de `assets/images/`), aceitando `size?`.
- `metro.config.js`: estende a config do Expo e ativa
  `watcher.healthCheck` como rede de segurança do watcher no Docker Windows.
- `docs/design-referencias.md`: guia de design travado com o time
  (referências Climatempo/Tempo iOS, tokens, mapa de telas e de assets).

### Imagens em `src/assets`

- `logo.png`: logo oficial, usada pelo componente `LogoPlaceholder` (a landing antiga foi removida).
- `img1.png`: ilustração usada na tela de login.
- `img2.png`: ilustração usada na tela de cadastro.

As imagens são carregadas com `require` e exibidas pelo componente `Image`.
`img1/img2` têm fundo branco chapado, por isso login/cadastro usam fundo
`#FFFFFF`; a home (sem imagens) usa `#F8FAFC` para contraste dos cards.

### Layout e teclado

As telas de login e cadastro usam três containers principais:

- `KeyboardAvoidingView`: ajusta a tela quando o teclado aparece. Usa
  `padding` no iOS e `height` no Android.
- `ScrollView`: permite rolagem em telas pequenas e mantém os toques nos
  campos com `keyboardShouldPersistTaps="handled"`.
- `View`: organiza o conteúdo visual da tela.

Os estilos são definidos com `StyleSheet.create`, mantendo cores, tamanhos,
espaçamentos e alinhamentos separados da estrutura JSX.

## Fluxo completo de interação

1. O aplicativo inicia em `/`, que redireciona para `/tabs/home` (sessão
   restaurada) ou `/login`.
2. No login, o usuário preenche email e senha e toca em **Entrar**. Erros
   aparecem na própria tela, com mensagens em português.
3. Sem conta, o usuário toca em **Cadastre-se**, escolhe o bairro na busca ou
   pelo GPS e cria a conta no Firebase Auth. O perfil (`users/{uid}`) é salvo
   no Firestore com `createdAt`.
4. A aba **Início** mostra a previsão de chuva das próximas 3 h (modelo final
   do PSI3) e a chance de alagamento do bairro, que combina a previsão com o
   histórico de `scores/{slug}`. Os favoritos trocam de bairro com um toque.
5. Na aba **Alertas**, o usuário troca o bairro, liga os avisos de chuva forte
   e de alagamento, cadastra os horários em que quer ser avisado e pode
   simular uma chuva moderada ou forte para ver o alerta disparar.
6. Quando a previsão entra em alerta dentro de um horário ativo, o app envia
   uma notificação local.

## Limitações atuais

- A config do Firebase está hardcoded em `src/lib/firebase.ts` (mover para
  `.env` com `EXPO_PUBLIC_*`).
- `scores`, `bairros` e `previsoes` são somente leitura no app; a escrita é
  feita pelos scripts `sync-firebase.mjs` e `sync-previsao.mjs` com Admin SDK.
- A previsão só se atualiza ao abrir o app ou puxar a tela; a publicação em
  `/previsoes/atual` ainda é manual (`npm run sync:previsao:apply`).
- O modelo usa uma única estação (INMET A301): treino em 2018–2019, validação
  em 2020 e teste em 2021. A chuva forte é rara (~1,4% das horas), então o
  alerta forte é mais preciso,
  porém cobre menos eventos que o de moderada ou forte.
- As notificações são locais: com o app fechado, só uma development build com
  push remoto avisaria o usuário.
- Tocar na notificação abre o app, mas ainda não leva direto à tela do alerta.

## Arquivos de configuração

### `package.json`

Esse arquivo identifica o projeto, lista as dependências e define os comandos
disponíveis:

- `npm start`: inicia o Expo diretamente no computador.
- `npm run android`: inicia o Expo com a opção de Android.
- `npm run ios`: inicia o Expo com a opção de iOS.
- `npm run web`: inicia a versão web do projeto.
- `npm run docker`: executa o script que detecta o IP e inicia o Docker Compose.
- `npm run docker:fresh`: limpa os caches do Metro, recria os containers e
  sobe tudo (fluxo oficial quando o celular mostra bundle antigo).

As dependências principais são `expo`, `expo-router`, `react-native`,
`firebase`, `@expo/vector-icons`, `expo-linear-gradient` e `zustand`.
O `package-lock.json` registra as versões exatas instaladas pelo `npm ci`
durante o build da imagem Docker.

### `app.json`

Esse arquivo contém as configurações do Expo:

- Nome, slug, versão e orientação do aplicativo.
- Ícone e ícones adaptativos do Android.
- Esquema `aplicativo` para links profundos.
- Configuração da splash screen.
- Expo Router como plugin de navegação.
- Metro como bundler da versão web.
- Rotas tipadas ativadas com `experiments.typedRoutes`.

### `tsconfig.json`

Estende a configuração padrão do Expo e mantém o modo estrito do TypeScript
ativado. O alias abaixo permite importar arquivos a partir de `src` sem usar
caminhos relativos longos:

```tsx
import { Button } from "@/components/button";
```

Nesse exemplo, `@/components/button` representa
`src/components/button.tsx`.

### `Dockerfile`

O `Dockerfile` cria a imagem de desenvolvimento seguindo estas etapas:

1. Usa a imagem `node:22-bookworm-slim`.
2. Define `/app` como diretório de trabalho.
3. Copia `package.json` e `package-lock.json`.
4. Executa `npm ci` para instalar as dependências de forma reproduzível.
5. Copia os arquivos do projeto para dentro da imagem.
6. Expõe a porta `8081`, usada pelo Metro/Expo.
7. Inicia `npx expo start --host lan`.

### `docker-compose.yml`

Esse arquivo define o serviço `expo`:

- Constrói a imagem usando o `Dockerfile`.
- Publica a porta `8081` do container no computador.
- Monta o código local em `/app` para permitir hot reload.
- Mantém `node_modules` em um volume Docker separado.
- Usa `REACT_NATIVE_PACKAGER_HOSTNAME` para o QR Code apontar para o IP do
  computador.
- Ativa polling para detectar alterações de arquivos em volumes do Docker
  Desktop no Windows.
- Mantém o terminal interativo para exibir o QR Code do Expo.

O Compose exige um valor para `REACT_NATIVE_PACKAGER_HOSTNAME`. Isso evita que
o projeto gere acidentalmente um QR Code com `127.0.0.1`, endereço que não pode
ser acessado pelo celular.

### `scripts/start-docker.ps1`

Esse script é o inicializador recomendado no Windows. Ele procura uma
interface de rede ativa com gateway padrão, seleciona o IPv4 dessa interface e
define a variável usada pelo Compose. Depois, executa:

```powershell
docker compose up --build
```

O parâmetro opcional `-HostIp` permite escolher manualmente o endereço quando
há VPN, Ethernet e Wi-Fi ativos ao mesmo tempo. O switch `-Fresh` executa o
fluxo `docker:fresh` (limpa caches do Metro e recria os containers):

```powershell
.\scripts\start-docker.ps1 -Fresh
```

### `.dockerignore`, `.env.example` e `.gitignore`

- `.dockerignore`: evita enviar `node_modules`, cache do Expo, arquivos nativos
  gerados e configurações locais para o contexto do Docker.
- `.env.example`: mostra o formato da variável de IP para execução manual e
  traz o bloco comentado `EXPO_PUBLIC_FIREBASE_*` (template para uma migração
  futura; a configuração atual está hardcoded em `src/lib/firebase.ts`).
- `.gitignore`: impede que dependências, caches, arquivos `.env` e credenciais
  nativas sejam versionados (inclui `.metro-health-check*`).

## Pré-requisitos

- Git (para clonar; opcional se o projeto já estiver na máquina).
- Node.js 18+ (para o `npm` e para o sync).
- Docker Desktop instalado e aberto.
- Docker Compose disponível no Docker Desktop.
- Android com o aplicativo Expo Go instalado.
- Computador e celular conectados à mesma rede Wi-Fi.
- Para o pipeline: Python 3.10+ (testado com 3.14).
- Para publicar regras em outro projeto: Firebase CLI autenticado (opcional).

## Iniciar o projeto

Abra o PowerShell na raiz do projeto e execute:

```powershell
npm run docker
```

Esse comando executa `scripts/start-docker.ps1`, que:

- Detecta automaticamente o IPv4 da interface de rede ativa.
- Ignora o endereço de loopback e os endereços do Docker.
- Define `REACT_NATIVE_PACKAGER_HOSTNAME` com o IP encontrado.
- Executa `docker compose up --build`.

O Expo será iniciado no container em modo LAN e exibirá o QR Code no
terminal. O Docker reutiliza o cache do build; a imagem só será reconstruída
de fato quando houver alterações no `Dockerfile`, no `package.json` ou no
`package-lock.json`.

Se o PowerShell bloquear a execução do script, use:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-docker.ps1
```

Também é possível executar o script diretamente:

```powershell
.\scripts\start-docker.ps1
```

## Acessar pelo Android Expo Go

1. Deixe o comando `npm run docker` em execução.
2. Aguarde o Expo exibir o QR Code no terminal.
3. Abra o Expo Go no Android.
4. Toque em **Scan QR code**.
5. Escaneie o QR Code fornecido pelo próprio Expo.

Não é necessário digitar a URL manualmente. O QR Code usará o IPv4 detectado
do computador e a porta `8081` publicada pelo Docker.

## IP manual

Em computadores com VPN ou mais de uma rede ativa, o script pode escolher a
interface errada. Nesse caso, informe o IPv4 manualmente:

```powershell
npm run docker -- -HostIp 192.168.1.100
```

Ou execute diretamente:

```powershell
.\scripts\start-docker.ps1 -HostIp 192.168.1.100
```

Para descobrir o IPv4 no Windows, execute `ipconfig` e use o endereço do
adaptador Wi-Fi ou Ethernet em uso. Não use o endereço do adaptador Docker,
normalmente iniciado por `172.`.

## Execução manual do Compose

O Compose exige que `REACT_NATIVE_PACKAGER_HOSTNAME` esteja definido para não
gerar um QR Code apontando para `127.0.0.1`. Para configurar manualmente:

```powershell
Copy-Item .env.example .env
```

Edite o arquivo `.env` e informe o IPv4 do computador:

```env
REACT_NATIVE_PACKAGER_HOSTNAME=192.168.1.100
```

Depois execute:

```powershell
docker compose up --build
```

Para parar o container, pressione `Ctrl+C` ou execute em outro terminal:

```powershell
docker compose down
```

## Problemas comuns

### `required variable REACT_NATIVE_PACKAGER_HOSTNAME is missing`

O Compose foi executado diretamente sem definir o IP. Use o comando automático:

```powershell
npm run docker
```

Ou configure o arquivo `.env` conforme explicado na seção de execução manual.

### `packager is not running at 127.0.0.1:8081`

O QR Code está apontando para o loopback. Pare o container e inicie usando:

```powershell
docker compose down
npm run docker
```

### O QR Code é lido, mas o projeto não abre

- Confirme que o celular e o computador estão na mesma rede Wi-Fi.
- Permita conexões de entrada na porta TCP `8081` no Firewall do Windows.
- Desative temporariamente VPN ou redes Wi-Fi convidadas.
- Confirme que o IP usado pertence ao computador, não ao Docker.
- Verifique se o Docker Desktop está aberto e com o Linux Engine em execução.

### O Docker daemon não está em execução

Abra o Docker Desktop, aguarde o Linux Engine iniciar e execute novamente:

```powershell
npm run docker
```

### Salvou o arquivo e o celular não atualizou (hot reload no Docker)

Causa comprovada aqui: no Docker Desktop (Windows), escritas feitas no
Windows não geram eventos de filesystem dentro do container (testado com
`fs.watch` no container: zero eventos ao salvar). Sem o evento, o Metro não
sabe que o arquivo mudou e continua servindo o bundle antigo.
`CHOKIDAR_USEPOLLING` não cobre o watcher do Metro.

O que fazer:

- Fluxo oficial neste repo quando travar (bundle antigo no celular):

```powershell
npm run docker:fresh
```

Ele limpa os caches do Metro, recria os containers e sobe tudo de novo.
O primeiro bundle demora mais porque é montado do zero — é o único caminho
100% determinístico neste ambiente.
- O `npm run docker` normal continua existindo e inalterado, mas pode
  servir bundle velho após edições (limitação do watcher, acima).
- Alternativa: rodar o Expo fora do Docker (`npx expo start --host lan`).
  No Windows os eventos de arquivo são nativos e o Fast Refresh é
  instantâneo. Isso não altera nada do Docker.

Detalhe técnico: `metro.config.js` mantém `watcher.healthCheck` ativado como
rede de segurança contra watchers totalmente mortos. Ele não cobre o caso
acima, onde o watcher funciona mas não enxerga escritas vindas do Windows.

## Verificar o TypeScript

Com o container em execução:

```powershell
docker compose exec expo npx tsc --noEmit
```
