#!/usr/bin/env node
// Sincroniza a previsão de chuva atual (3h) do módulo de ML com o Firestore
// em /previsoes/atual (compatível com a regra read-only de firestore.rules).
//
// Uso:
//   node scripts/sync-previsao.mjs                  # dry-run (mostra os dados)
//   node scripts/sync-previsao.mjs --apply          # grava em /previsoes/atual
//   node scripts/sync-previsao.mjs --credentials C:\caminho\conta.json --apply

import { existsSync, readFileSync } from "node:fs";
import { createSign } from "node:crypto";
import { fileURLToPath } from "node:url";
import { dirname, join, resolve } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(__dirname, "..");
const DEFAULT_PREVISAO_JSON = join(
  ROOT,
  "src",
  "backend",
  "ml",
  "outputs",
  "previsao.json",
);

function argumento(nome) {
  const indice = process.argv.indexOf(nome);
  return indice === -1 ? null : process.argv[indice + 1];
}

const aplicar = process.argv.includes("--apply");
const arquivoPrevisao = resolve(
  argumento("--file") ?? DEFAULT_PREVISAO_JSON,
);
const credenciaisPath =
  argumento("--credentials") ?? process.env.GOOGLE_APPLICATION_CREDENTIALS;

if (!existsSync(arquivoPrevisao)) {
  console.error(
    `Arquivo de previsão não encontrado: ${arquivoPrevisao}\n` +
      "Gere antes com:\n" +
      "  src\\backend\\ml\\.venv\\Scripts\\python.exe src\\backend\\ml\\collect_inmet.py\n" +
      "  src\\backend\\ml\\.venv\\Scripts\\python.exe src\\backend\\ml\\predict.py --saida src\\backend\\ml\\outputs\\previsao.json",
  );
  process.exit(1);
}

const firebaseTs = readFileSync(
  join(ROOT, "src", "lib", "firebase.ts"),
  "utf8",
);
const PROJECT = firebaseTs.match(/projectId\s*:\s*"([^"]+)"/)?.[1];
if (!PROJECT) {
  console.error("Não encontrei projectId em src/lib/firebase.ts");
  process.exit(1);
}

const bruto = JSON.parse(readFileSync(arquivoPrevisao, "utf8"));
if (!bruto.probabilidades || !bruto.nivel_chuva) {
  console.error(
    "O arquivo não está no formato do modelo final (LogisticRegression v1.0.0).\n" +
      "Gere de novo com: python src/backend/ml/predict.py --saida src/backend/ml/outputs/previsao.json",
  );
  process.exit(1);
}
const probs = bruto.probabilidades;
const chances = bruto.chances_estimadas ?? {};
const alertas = bruto.alertas ?? {};
const obs = bruto.observacao ?? {};

const atualizadoEm = new Date().toISOString();
const geradoEm = bruto.gerado_em
  ? new Date(bruto.gerado_em).toISOString()
  : atualizadoEm;

const num = (v, padrao = 0) =>
  v !== null && v !== undefined && Number.isFinite(Number(v)) ? Number(v) : padrao;

const resumo = {
  gerado_em: geradoEm,
  atualizado_em: atualizadoEm,
  modelo_versao: String(bruto.modelo?.versao ?? "1.0.0"),
  nivel_chuva: String(bruto.nivel_chuva),
  nivel_modelo: String(bruto.nivel ?? "sem_alerta"),
  classe_mais_provavel: String(bruto.classe_mais_provavel ?? ""),
  alerta: Boolean(alertas.chuva_forte?.ativo),
  monitoramento: Boolean(alertas.chuva_moderada_ou_forte?.ativo),
  mensagem: String(bruto.mensagem ?? ""),
  recomendacao: String(
    bruto.recomendacao ??
      "Sem indicativo de chuva relevante nas próximas 3 horas.",
  ),
  prob_sem_chuva: num(probs.sem_chuva),
  prob_fraca: num(probs.fraca),
  prob_moderada: num(probs.moderada),
  prob_forte: num(probs.forte),
  prob_chuva: num(bruto.prob_chuva),
  prob_moderada_ou_forte: num(bruto.prob_moderada_ou_forte),
  limiar_forte: num(alertas.chuva_forte?.limiar, 0.28),
  limiar_moderada_ou_forte: num(alertas.chuva_moderada_ou_forte?.limiar, 0.49),
  // -1 = calibração indisponível (o app cai para as probabilidades do modelo)
  chance_chuva: num(chances.chuva, -1),
  chance_moderada_ou_forte: num(chances.moderada_ou_forte, -1),
  chance_forte: num(chances.forte, -1),
  chuva_1h_mm: num(obs.chuva_1h_mm),
  chuva_3h_mm: num(obs.chuva_3h_mm),
  observacao_utc: String(obs.datetime_utc ?? ""),
  observacao_local: String(obs.datetime_local ?? ""),
  fonte_observacao: String(obs.fonte ?? "INMET A301"),
};

const pct = (v) => `${(v * 100).toFixed(1)}%`;

console.log(`Projeto: ${PROJECT}`);
console.log(`Destino: /previsoes/atual`);
console.log(`Nível de chuva (3h): ${resumo.nivel_chuva} (${resumo.nivel_modelo})`);
console.log(
  `Probabilidades do modelo: sem chuva ${pct(resumo.prob_sem_chuva)} | fraca ${pct(resumo.prob_fraca)} | moderada ${pct(resumo.prob_moderada)} | forte ${pct(resumo.prob_forte)}`,
);
console.log(
  `Alertas: forte ${resumo.alerta ? "ATIVO" : "-"} (P ${pct(resumo.prob_forte)} >= ${pct(resumo.limiar_forte)}) | moderada/forte ${resumo.monitoramento ? "ATIVO" : "-"} (P ${pct(resumo.prob_moderada_ou_forte)} >= ${pct(resumo.limiar_moderada_ou_forte)})`,
);
if (resumo.chance_chuva >= 0) {
  console.log(
    `Chance estimada (calibrada): chuva ${pct(resumo.chance_chuva)} | moderada/forte ${pct(resumo.chance_moderada_ou_forte)} | forte ${pct(resumo.chance_forte)}`,
  );
}
console.log(
  `Observação (${resumo.fonte_observacao}): 1h=${resumo.chuva_1h_mm} mm | 3h=${resumo.chuva_3h_mm} mm | ${resumo.observacao_local}`,
);
console.log(`Recomendação: ${resumo.recomendacao}`);

if (!aplicar) {
  console.log("\nDry-run: nada foi gravado. Use --apply para sincronizar.");
  process.exit(0);
}

if (!credenciaisPath) {
  console.error(
    "Defina GOOGLE_APPLICATION_CREDENTIALS ou passe --credentials <arquivo> para usar --apply.",
  );
  process.exit(1);
}

const credenciais = JSON.parse(readFileSync(resolve(credenciaisPath), "utf8"));
if (credenciais.type !== "service_account") {
  console.error("A credencial não é uma service account.");
  process.exit(1);
}
if (credenciais.project_id !== PROJECT) {
  console.error(
    `Credencial do projeto "${credenciais.project_id}" não confere com o app ("${PROJECT}").`,
  );
  process.exit(1);
}

async function obterAccessToken() {
  const agora = Math.floor(Date.now() / 1000);
  const b64 = (obj) => Buffer.from(JSON.stringify(obj)).toString("base64url");
  const unsigned =
    b64({ alg: "RS256", typ: "JWT" }) +
    "." +
    b64({
      iss: credenciais.client_email,
      scope: "https://www.googleapis.com/auth/datastore",
      aud: credenciais.token_uri,
      iat: agora,
      exp: agora + 3600,
    });

  const assinatura = createSign("RSA-SHA256")
    .update(unsigned)
    .sign(credenciais.private_key)
    .toString("base64url");

  const resposta = await fetch(credenciais.token_uri, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body:
      "grant_type=" +
      encodeURIComponent("urn:ietf:params:oauth:grant-type:jwt-bearer") +
      "&assertion=" +
      encodeURIComponent(`${unsigned}.${assinatura}`),
  });

  const corpo = await resposta.json().catch(() => ({}));
  if (!resposta.ok || !corpo.access_token) {
    throw new Error(
      `Falha ao obter token (HTTP ${resposta.status}): ${
        corpo.error_description ?? corpo.error ?? "?"
      }`,
    );
  }
  return corpo.access_token;
}

const fields = {
  gerado_em: { timestampValue: resumo.gerado_em },
  atualizado_em: { timestampValue: resumo.atualizado_em },
};
for (const [chave, valor] of Object.entries(resumo)) {
  if (chave in fields) continue;
  if (typeof valor === "boolean") fields[chave] = { booleanValue: valor };
  else if (typeof valor === "number") fields[chave] = { doubleValue: valor };
  else fields[chave] = { stringValue: valor };
}

// Campos do modelo antigo (Random Forest): entram na máscara sem valor para
// serem apagados do documento e não confundirem o app.
const CAMPOS_ANTIGOS = [
  "probabilidade_3h_acum_10mm",
  "limiar_atencao_3h_acum_10mm",
  "limiar_forte_3h_acum_10mm",
  "probabilidade_3h_10mm",
  "probabilidade_3h_5mm",
];

const token = await obterAccessToken();
const FS_DOCS = `https://firestore.googleapis.com/v1/projects/${PROJECT}/databases/(default)/documents`;

const resposta = await fetch(`${FS_DOCS}:commit`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    writes: [
      {
        update: {
          name: `projects/${PROJECT}/databases/(default)/documents/previsoes/atual`,
          fields,
        },
        updateMask: { fieldPaths: [...Object.keys(fields), ...CAMPOS_ANTIGOS] },
      },
    ],
  }),
});

const corpo = await resposta.json().catch(() => ({}));
if (!resposta.ok) {
  throw new Error(
    `Commit falhou (HTTP ${resposta.status}): ${
      corpo.error?.message ?? corpo.error?.status ?? "?"
    }`,
  );
}

console.log(`\nGravado com sucesso em /previsoes/atual (${atualizadoEm}).`);
