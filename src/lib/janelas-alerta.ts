export type TipoJanela =
  | "madrugada"
  | "manha"
  | "tarde"
  | "noite"
  | "customizado";

export type JanelaAlerta = {
  id: string;
  tipo: TipoJanela;
  inicio: string;
  fim: string;
  ativo: boolean;
};

export type DadosJanela = Pick<JanelaAlerta, "tipo" | "inicio" | "fim">;

export type ResultadoLista =
  | { ok: true; lista: JanelaAlerta[] }
  | { ok: false; erro: string };

export const LIMITE_JANELAS = 8;

export const ORDEM_TIPOS: TipoJanela[] = [
  "madrugada",
  "manha",
  "tarde",
  "noite",
  "customizado",
];

export const INFO_TIPOS: Record<
  TipoJanela,
  { rotulo: string; inicio: string; fim: string }
> = {
  madrugada: { rotulo: "Madrugada", inicio: "00:00", fim: "06:00" },
  manha: { rotulo: "Manhã", inicio: "06:00", fim: "12:00" },
  tarde: { rotulo: "Tarde", inicio: "12:00", fim: "18:00" },
  noite: { rotulo: "Noite", inicio: "18:00", fim: "00:00" },
  customizado: { rotulo: "Customizado", inicio: "08:00", fim: "10:00" },
};

const REGEX_HORARIO = /^([01]\d|2[0-3]):([0-5]\d)$/;

export function ehTipoJanela(valor: unknown): valor is TipoJanela {
  return (
    typeof valor === "string" && (ORDEM_TIPOS as string[]).includes(valor)
  );
}

export function paraMinutos(horario: string): number | null {
  const partes = REGEX_HORARIO.exec(horario);
  return partes ? Number(partes[1]) * 60 + Number(partes[2]) : null;
}

export function mascararHorario(texto: string): string {
  const digitos = texto.replace(/\D/g, "").slice(0, 4);
  if (digitos.length <= 2) return digitos;
  return `${digitos.slice(0, 2)}:${digitos.slice(2)}`;
}

export function descreverJanela(
  janela: Pick<JanelaAlerta, "inicio" | "fim">,
): string {
  return `${janela.inicio} – ${janela.fim}`;
}

export function gerarIdJanela(): string {
  return `janela-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 6)}`;
}

export function ordenarJanelas(lista: JanelaAlerta[]): JanelaAlerta[] {
  return [...lista].sort((a, b) => {
    const inicioA = paraMinutos(a.inicio) ?? 0;
    const inicioB = paraMinutos(b.inicio) ?? 0;
    if (inicioA !== inicioB) return inicioA - inicioB;
    return (paraMinutos(a.fim) ?? 0) - (paraMinutos(b.fim) ?? 0);
  });
}

function dadosCanonicos(dados: DadosJanela): DadosJanela {
  if (dados.tipo === "customizado") {
    return { tipo: "customizado", inicio: dados.inicio, fim: dados.fim };
  }
  const { inicio, fim } = INFO_TIPOS[dados.tipo];
  return { tipo: dados.tipo, inicio, fim };
}

export function validarJanela(
  dados: DadosJanela,
  existentes: JanelaAlerta[],
  idAtual: string | null,
): string | null {
  if (!ehTipoJanela(dados.tipo)) return "Escolha um tipo de horário.";

  if (idAtual === null && existentes.length >= LIMITE_JANELAS) {
    return `Você pode ter no máximo ${LIMITE_JANELAS} horários.`;
  }

  if (
    dados.tipo !== "customizado" &&
    existentes.some((j) => j.id !== idAtual && j.tipo === dados.tipo)
  ) {
    return `${INFO_TIPOS[dados.tipo].rotulo} já foi adicionada.`;
  }

  const inicio = paraMinutos(dados.inicio);
  const fim = paraMinutos(dados.fim);
  if (inicio === null || fim === null) {
    return "Use o formato HH:MM, entre 00:00 e 23:59.";
  }
  if (inicio === fim) return "O início e o fim não podem ser iguais.";

  return null;
}

export function adicionarJanela(
  lista: JanelaAlerta[],
  dados: DadosJanela,
): ResultadoLista {
  const canonicos = dadosCanonicos(dados);
  const erro = validarJanela(canonicos, lista, null);
  if (erro) return { ok: false, erro };

  const nova: JanelaAlerta = {
    id: gerarIdJanela(),
    ...canonicos,
    ativo: true,
  };
  return { ok: true, lista: ordenarJanelas([...lista, nova]) };
}

export function atualizarJanela(
  lista: JanelaAlerta[],
  id: string,
  dados: DadosJanela,
): ResultadoLista {
  const atual = lista.find((j) => j.id === id);
  if (!atual) return { ok: false, erro: "Horário não encontrado." };

  const canonicos = dadosCanonicos(dados);
  const erro = validarJanela(canonicos, lista, id);
  if (erro) return { ok: false, erro };

  return {
    ok: true,
    lista: ordenarJanelas(
      lista.map((j) => (j.id === id ? { ...j, ...canonicos } : j)),
    ),
  };
}

export function removerJanela(
  lista: JanelaAlerta[],
  id: string,
): ResultadoLista {
  if (!lista.some((j) => j.id === id)) {
    return { ok: false, erro: "Horário não encontrado." };
  }
  return { ok: true, lista: lista.filter((j) => j.id !== id) };
}

export function alternarJanela(
  lista: JanelaAlerta[],
  id: string,
  ativo: boolean,
): ResultadoLista {
  if (!lista.some((j) => j.id === id)) {
    return { ok: false, erro: "Horário não encontrado." };
  }
  return {
    ok: true,
    lista: lista.map((j) => (j.id === id ? { ...j, ativo } : j)),
  };
}

export function normalizarJanelas(valor: unknown): JanelaAlerta[] {
  if (!Array.isArray(valor)) return [];

  const lista: JanelaAlerta[] = [];
  const ids = new Set<string>();

  for (const item of valor) {
    if (typeof item !== "object" || item === null) continue;
    const bruto = item as Record<string, unknown>;

    if (!ehTipoJanela(bruto.tipo)) continue;
    if (typeof bruto.inicio !== "string" || typeof bruto.fim !== "string") {
      continue;
    }

    const inicio = paraMinutos(bruto.inicio);
    const fim = paraMinutos(bruto.fim);
    if (inicio === null || fim === null || inicio === fim) continue;

    const id =
      typeof bruto.id === "string" && bruto.id && !ids.has(bruto.id)
        ? bruto.id
        : gerarIdJanela();
    ids.add(id);

    lista.push({
      id,
      tipo: bruto.tipo,
      inicio: bruto.inicio,
      fim: bruto.fim,
      ativo: bruto.ativo !== false,
    });

    if (lista.length >= LIMITE_JANELAS) break;
  }

  return ordenarJanelas(lista);
}

export function dentroDaJanela(
  janela: Pick<JanelaAlerta, "inicio" | "fim">,
  minutoDoDia: number,
): boolean {
  const inicio = paraMinutos(janela.inicio);
  const fim = paraMinutos(janela.fim);
  if (inicio === null || fim === null || inicio === fim) return false;

  if (inicio < fim) return minutoDoDia >= inicio && minutoDoDia < fim;
  return minutoDoDia >= inicio || minutoDoDia < fim;
}

export function dentroDeAlgumaJanela(
  janelas: JanelaAlerta[],
  agora: Date = new Date(),
): boolean {
  if (janelas.length === 0) return true;
  const minutoDoDia = agora.getHours() * 60 + agora.getMinutes();
  return janelas.some((j) => j.ativo && dentroDaJanela(j, minutoDoDia));
}
