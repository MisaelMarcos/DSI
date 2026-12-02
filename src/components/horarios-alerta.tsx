import { Ionicons } from "@expo/vector-icons";
import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
} from "react-native";

import { Button } from "@/components/button";
import { Input } from "@/components/input";
import { MensagemInline } from "@/components/mensagem-inline";
import { useJanelasAlerta } from "@/hooks/useJanelasAlerta";
import {
  INFO_TIPOS,
  LIMITE_JANELAS,
  ORDEM_TIPOS,
  descreverJanela,
  mascararHorario,
  type JanelaAlerta,
  type TipoJanela,
} from "@/lib/janelas-alerta";

const ICONES: Record<TipoJanela, keyof typeof Ionicons.glyphMap> = {
  madrugada: "moon-outline",
  manha: "sunny-outline",
  tarde: "partly-sunny-outline",
  noite: "cloudy-night-outline",
  customizado: "time-outline",
};

type Editor = {
  idEdicao: string | null;
  tipo: TipoJanela;
  inicio: string;
  fim: string;
  erro: string | null;
  salvando: boolean;
};

export function HorariosAlerta() {
  const { janelas, carregando, criar, atualizar, remover, alternar } =
    useJanelasAlerta();
  const [editor, setEditor] = useState<Editor | null>(null);
  const [confirmandoId, setConfirmandoId] = useState<string | null>(null);
  const [erroLista, setErroLista] = useState<string | null>(null);

  const limiteAtingido = janelas.length >= LIMITE_JANELAS;

  function tipoJaUsado(tipo: TipoJanela, idAtual: string | null): boolean {
    return (
      tipo !== "customizado" &&
      janelas.some((j) => j.id !== idAtual && j.tipo === tipo)
    );
  }

  function abrirCriacao() {
    const tipo =
      ORDEM_TIPOS.find((t) => !tipoJaUsado(t, null)) ?? "customizado";
    setErroLista(null);
    setEditor({
      idEdicao: null,
      tipo,
      inicio: INFO_TIPOS[tipo].inicio,
      fim: INFO_TIPOS[tipo].fim,
      erro: null,
      salvando: false,
    });
  }

  function abrirEdicao(janela: JanelaAlerta) {
    setErroLista(null);
    setConfirmandoId(null);
    setEditor({
      idEdicao: janela.id,
      tipo: janela.tipo,
      inicio: janela.inicio,
      fim: janela.fim,
      erro: null,
      salvando: false,
    });
  }

  function escolherTipo(tipo: TipoJanela) {
    setEditor((atual) =>
      atual
        ? {
            ...atual,
            tipo,
            inicio: INFO_TIPOS[tipo].inicio,
            fim: INFO_TIPOS[tipo].fim,
            erro: null,
          }
        : atual,
    );
  }

  async function salvarEditor() {
    if (!editor) return;
    setEditor({ ...editor, salvando: true, erro: null });

    const dados = {
      tipo: editor.tipo,
      inicio: editor.inicio,
      fim: editor.fim,
    };
    const resultado = editor.idEdicao
      ? await atualizar(editor.idEdicao, dados)
      : await criar(dados);

    if (resultado.ok) {
      setEditor(null);
    } else {
      setEditor({ ...editor, salvando: false, erro: resultado.erro });
    }
  }

  async function alterarAtivo(id: string, ativo: boolean) {
    const resultado = await alternar(id, ativo);
    setErroLista(resultado.ok ? null : resultado.erro);
  }

  async function excluir(id: string) {
    const resultado = await remover(id);
    setConfirmandoId(null);
    setErroLista(resultado.ok ? null : resultado.erro);
  }

  return (
    <View style={styles.secao}>
      <View style={styles.cabecalho}>
        <Text style={styles.titulo}>Horários dos avisos</Text>

        <Pressable
          disabled={limiteAtingido}
          onPress={abrirCriacao}
          style={({ pressed }) => [
            styles.botaoAdicionar,
            (pressed || limiteAtingido) && styles.pressionado,
          ]}
          accessibilityRole="button"
          accessibilityLabel="Adicionar horário"
        >
          <Ionicons name="add" size={16} color="#2563EB" />
          <Text style={styles.botaoAdicionarTexto}>Adicionar</Text>
        </Pressable>
      </View>

      <Text style={styles.dica}>
        {janelas.length === 0
          ? "Nenhum horário definido: você recebe avisos a qualquer hora."
          : "Os avisos só são enviados dentro dos horários ativos."}
      </Text>

      {erroLista ? (
        <View style={styles.mensagem}>
          <MensagemInline
            tipo="erro"
            texto={erroLista}
            aoFechar={() => setErroLista(null)}
          />
        </View>
      ) : null}

      {carregando && janelas.length === 0 ? (
        <View style={styles.vazio}>
          <ActivityIndicator color="#2563EB" />
        </View>
      ) : janelas.length === 0 ? (
        <View style={styles.vazio}>
          <Ionicons name="time-outline" size={28} color="#94A3B8" />
          <Text style={styles.vazioTitulo}>Sem horários</Text>
          <Text style={styles.vazioDescricao}>
            Escolha Madrugada, Manhã, Tarde, Noite ou crie um horário
            customizado.
          </Text>
        </View>
      ) : (
        <View style={styles.lista}>
          {janelas.map((janela, indice) => (
            <View key={janela.id}>
              {indice > 0 ? <View style={styles.divisor} /> : null}

              <View style={styles.linha}>
                <View
                  style={[
                    styles.icone,
                    !janela.ativo && styles.iconeInativo,
                  ]}
                >
                  <Ionicons
                    name={ICONES[janela.tipo]}
                    size={20}
                    color={janela.ativo ? "#2563EB" : "#94A3B8"}
                  />
                </View>

                <View style={styles.textos}>
                  <Text
                    style={[
                      styles.rotulo,
                      !janela.ativo && styles.rotuloInativo,
                    ]}
                  >
                    {INFO_TIPOS[janela.tipo].rotulo}
                  </Text>
                  <Text style={styles.faixa}>{descreverJanela(janela)}</Text>
                </View>

                <Switch
                  value={janela.ativo}
                  onValueChange={(valor) => alterarAtivo(janela.id, valor)}
                  trackColor={{ false: "#CBD5E1", true: "#93C5FD" }}
                  thumbColor={janela.ativo ? "#2563EB" : "#FFFFFF"}
                />

                <Pressable
                  onPress={() => abrirEdicao(janela)}
                  hitSlop={8}
                  style={styles.acao}
                  accessibilityRole="button"
                  accessibilityLabel={`Editar ${INFO_TIPOS[janela.tipo].rotulo}`}
                >
                  <Ionicons name="create-outline" size={20} color="#475569" />
                </Pressable>

                <Pressable
                  onPress={() => setConfirmandoId(janela.id)}
                  hitSlop={8}
                  style={styles.acao}
                  accessibilityRole="button"
                  accessibilityLabel={`Excluir ${INFO_TIPOS[janela.tipo].rotulo}`}
                >
                  <Ionicons name="trash-outline" size={20} color="#DC2626" />
                </Pressable>
              </View>

              {confirmandoId === janela.id ? (
                <View style={styles.confirmacao}>
                  <Text style={styles.confirmacaoTexto}>
                    Excluir este horário?
                  </Text>
                  <View style={styles.confirmacaoBotoes}>
                    <Pressable
                      onPress={() => setConfirmandoId(null)}
                      style={styles.confirmacaoCancelar}
                    >
                      <Text style={styles.confirmacaoCancelarTexto}>
                        Cancelar
                      </Text>
                    </Pressable>
                    <Pressable
                      onPress={() => excluir(janela.id)}
                      style={styles.confirmacaoExcluir}
                    >
                      <Text style={styles.confirmacaoExcluirTexto}>
                        Excluir
                      </Text>
                    </Pressable>
                  </View>
                </View>
              ) : null}
            </View>
          ))}
        </View>
      )}

      <Modal
        visible={editor !== null}
        transparent
        animationType="slide"
        onRequestClose={() => setEditor(null)}
      >
        <KeyboardAvoidingView
          style={styles.modalRaiz}
          behavior={Platform.OS === "ios" ? "padding" : undefined}
        >
          <Pressable
            style={styles.modalFundo}
            onPress={() => (editor?.salvando ? null : setEditor(null))}
          />

          {editor ? (
            <View style={styles.modalFolha}>
              <Text style={styles.modalTitulo}>
                {editor.idEdicao ? "Editar horário" : "Novo horário"}
              </Text>

              <ScrollView
                keyboardShouldPersistTaps="handled"
                showsVerticalScrollIndicator={false}
              >
                <View style={styles.chips}>
                  {ORDEM_TIPOS.map((tipo) => {
                    const selecionado = editor.tipo === tipo;
                    const usado = tipoJaUsado(tipo, editor.idEdicao);
                    return (
                      <Pressable
                        key={tipo}
                        disabled={usado || editor.salvando}
                        onPress={() => escolherTipo(tipo)}
                        style={[
                          styles.chip,
                          selecionado && styles.chipSelecionado,
                          usado && styles.chipDesabilitado,
                        ]}
                      >
                        <Ionicons
                          name={ICONES[tipo]}
                          size={16}
                          color={selecionado ? "#FFFFFF" : "#475569"}
                        />
                        <Text
                          style={[
                            styles.chipTexto,
                            selecionado && styles.chipTextoSelecionado,
                          ]}
                        >
                          {INFO_TIPOS[tipo].rotulo}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>

                {editor.tipo === "customizado" ? (
                  <View style={styles.camposHorario}>
                    <View style={styles.campo}>
                      <Text style={styles.campoRotulo}>Início</Text>
                      <Input
                        value={editor.inicio}
                        onChangeText={(texto) =>
                          setEditor({
                            ...editor,
                            inicio: mascararHorario(texto),
                            erro: null,
                          })
                        }
                        placeholder="HH:MM"
                        keyboardType="number-pad"
                        maxLength={5}
                        editable={!editor.salvando}
                        error={Boolean(editor.erro)}
                      />
                    </View>

                    <View style={styles.campo}>
                      <Text style={styles.campoRotulo}>Fim</Text>
                      <Input
                        value={editor.fim}
                        onChangeText={(texto) =>
                          setEditor({
                            ...editor,
                            fim: mascararHorario(texto),
                            erro: null,
                          })
                        }
                        placeholder="HH:MM"
                        keyboardType="number-pad"
                        maxLength={5}
                        editable={!editor.salvando}
                        error={Boolean(editor.erro)}
                      />
                    </View>
                  </View>
                ) : (
                  <View style={styles.previa}>
                    <Ionicons name="time-outline" size={18} color="#2563EB" />
                    <Text style={styles.previaTexto}>
                      {descreverJanela(editor)}
                    </Text>
                  </View>
                )}

                {editor.erro ? (
                  <View style={styles.mensagem}>
                    <MensagemInline tipo="erro" texto={editor.erro} />
                  </View>
                ) : null}

                <View style={styles.modalBotoes}>
                  <Button
                    label="Salvar"
                    loading={editor.salvando}
                    onPress={salvarEditor}
                  />
                  <Button
                    label="Cancelar"
                    variant="white"
                    disabled={editor.salvando}
                    onPress={() => setEditor(null)}
                  />
                </View>
              </ScrollView>
            </View>
          ) : null}
        </KeyboardAvoidingView>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  secao: {
    marginBottom: 24,
  },
  cabecalho: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 4,
  },
  titulo: {
    color: "#334155",
    fontSize: 15,
    fontWeight: "700",
  },
  dica: {
    color: "#64748B",
    fontSize: 13,
    marginBottom: 10,
  },
  mensagem: {
    marginBottom: 12,
  },
  botaoAdicionar: {
    flexDirection: "row",
    alignItems: "center",
    gap: 4,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: "#EFF6FF",
  },
  botaoAdicionarTexto: {
    color: "#2563EB",
    fontSize: 13,
    fontWeight: "700",
  },
  pressionado: {
    opacity: 0.6,
  },
  lista: {
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    paddingHorizontal: 16,
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  divisor: {
    height: StyleSheet.hairlineWidth,
    backgroundColor: "#E2E8F0",
  },
  linha: {
    flexDirection: "row",
    alignItems: "center",
    paddingVertical: 12,
    gap: 10,
  },
  icone: {
    width: 38,
    height: 38,
    borderRadius: 12,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#EFF6FF",
  },
  iconeInativo: {
    backgroundColor: "#F1F5F9",
  },
  textos: {
    flex: 1,
  },
  rotulo: {
    color: "#0F172A",
    fontSize: 15,
    fontWeight: "600",
  },
  rotuloInativo: {
    color: "#94A3B8",
  },
  faixa: {
    color: "#64748B",
    fontSize: 13,
    marginTop: 2,
  },
  acao: {
    padding: 4,
  },
  confirmacao: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    padding: 12,
    marginBottom: 12,
    borderRadius: 12,
    backgroundColor: "#FEF2F2",
    borderWidth: 1,
    borderColor: "#FECACA",
  },
  confirmacaoTexto: {
    color: "#991B1B",
    fontSize: 13,
    fontWeight: "600",
  },
  confirmacaoBotoes: {
    flexDirection: "row",
    gap: 8,
  },
  confirmacaoCancelar: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 8,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  confirmacaoCancelarTexto: {
    color: "#475569",
    fontSize: 13,
    fontWeight: "600",
  },
  confirmacaoExcluir: {
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: 8,
    backgroundColor: "#DC2626",
  },
  confirmacaoExcluirTexto: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "700",
  },
  vazio: {
    alignItems: "center",
    gap: 6,
    backgroundColor: "#FFFFFF",
    borderRadius: 16,
    padding: 24,
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  vazioTitulo: {
    color: "#0F172A",
    fontSize: 16,
    fontWeight: "700",
  },
  vazioDescricao: {
    color: "#64748B",
    fontSize: 13,
    lineHeight: 19,
    textAlign: "center",
  },
  modalRaiz: {
    flex: 1,
    justifyContent: "flex-end",
  },
  modalFundo: {
    position: "absolute",
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    backgroundColor: "rgba(15, 23, 42, 0.45)",
  },
  modalFolha: {
    maxHeight: "85%",
    backgroundColor: "#F8FAFC",
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    paddingHorizontal: 20,
    paddingTop: 20,
    paddingBottom: 28,
  },
  modalTitulo: {
    color: "#0F172A",
    fontSize: 20,
    fontWeight: "800",
    marginBottom: 16,
  },
  chips: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    marginBottom: 16,
  },
  chip: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    backgroundColor: "#FFFFFF",
  },
  chipSelecionado: {
    backgroundColor: "#2563EB",
    borderColor: "#2563EB",
  },
  chipDesabilitado: {
    opacity: 0.4,
  },
  chipTexto: {
    color: "#475569",
    fontSize: 14,
    fontWeight: "600",
  },
  chipTextoSelecionado: {
    color: "#FFFFFF",
  },
  camposHorario: {
    flexDirection: "row",
    gap: 12,
    marginBottom: 16,
  },
  campo: {
    flex: 1,
    gap: 6,
  },
  campoRotulo: {
    color: "#64748B",
    fontSize: 12,
    fontWeight: "600",
  },
  previa: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    padding: 14,
    marginBottom: 16,
    borderRadius: 12,
    backgroundColor: "#EFF6FF",
  },
  previaTexto: {
    color: "#1D4ED8",
    fontSize: 15,
    fontWeight: "700",
  },
  modalBotoes: {
    gap: 10,
    marginTop: 4,
  },
});
