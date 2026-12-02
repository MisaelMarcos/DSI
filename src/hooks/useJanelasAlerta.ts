import { useEffect } from "react";
import { create } from "zustand";

import { useSession } from "@/contexts/sessionContext";
import {
  adicionarJanela,
  alternarJanela,
  atualizarJanela,
  removerJanela,
  type DadosJanela,
  type JanelaAlerta,
  type ResultadoLista,
} from "@/lib/janelas-alerta";
import {
  carregarJanelasAlerta,
  salvarJanelasAlerta,
} from "@/services/janelas-alerta";

export type ResultadoJanela = { ok: true } | { ok: false; erro: string };

type JanelasStore = {
  uidAtual: string | null;
  janelas: JanelaAlerta[];
  carregando: boolean;
  salvando: boolean;
  definirEstado: (parcial: Partial<JanelasStore>) => void;
};

const useJanelasStore = create<JanelasStore>((set) => ({
  uidAtual: null,
  janelas: [],
  carregando: true,
  salvando: false,
  definirEstado: (parcial) => set(parcial),
}));

export function useJanelasAlerta() {
  const { user } = useSession();
  const { uidAtual, janelas, carregando, salvando, definirEstado } =
    useJanelasStore();

  useEffect(() => {
    if (!user) {
      definirEstado({
        uidAtual: null,
        janelas: [],
        carregando: false,
        salvando: false,
      });
      return;
    }

    if (uidAtual === user.uid) return;
    definirEstado({ uidAtual: user.uid, carregando: true });

    carregarJanelasAlerta(user.uid)
      .then((lista) => definirEstado({ janelas: lista, carregando: false }))
      .catch(() => definirEstado({ carregando: false }));
  }, [user, uidAtual, definirEstado]);

  async function aplicar(
    operacao: (atual: JanelaAlerta[]) => ResultadoLista,
  ): Promise<ResultadoJanela> {
    if (!user) return { ok: false, erro: "Faça login para continuar." };

    const anterior = useJanelasStore.getState().janelas;
    const resultado = operacao(anterior);
    if (!resultado.ok) return { ok: false, erro: resultado.erro };

    definirEstado({ janelas: resultado.lista, salvando: true });
    try {
      await salvarJanelasAlerta(user.uid, resultado.lista);
      return { ok: true };
    } catch {
      definirEstado({ janelas: anterior });
      return { ok: false, erro: "Não foi possível salvar. Tente novamente." };
    } finally {
      definirEstado({ salvando: false });
    }
  }

  return {
    janelas,
    carregando,
    salvando,
    criar: (dados: DadosJanela) =>
      aplicar((atual) => adicionarJanela(atual, dados)),
    atualizar: (id: string, dados: DadosJanela) =>
      aplicar((atual) => atualizarJanela(atual, id, dados)),
    remover: (id: string) => aplicar((atual) => removerJanela(atual, id)),
    alternar: (id: string, ativo: boolean) =>
      aplicar((atual) => alternarJanela(atual, id, ativo)),
  };
}
