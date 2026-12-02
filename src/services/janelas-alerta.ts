import AsyncStorage from "@react-native-async-storage/async-storage";
import { doc, getDoc, setDoc } from "firebase/firestore";

import { db } from "@/lib/firebase";
import { normalizarJanelas, type JanelaAlerta } from "@/lib/janelas-alerta";

function chaveLocal(uid: string): string {
  return `@AlertaChuva:${uid}:janelas`;
}

export async function carregarJanelasAlerta(
  uid: string,
): Promise<JanelaAlerta[]> {
  const salvo = await AsyncStorage.getItem(chaveLocal(uid));

  if (salvo !== null) {
    try {
      return normalizarJanelas(JSON.parse(salvo));
    } catch {
      return [];
    }
  }

  try {
    const snap = await getDoc(doc(db, "users", uid));
    if (snap.exists()) {
      const janelas = normalizarJanelas(snap.data().janelasAlerta);
      await AsyncStorage.setItem(chaveLocal(uid), JSON.stringify(janelas));
      return janelas;
    }
  } catch {
    return [];
  }

  return [];
}

export async function salvarJanelasAlerta(
  uid: string,
  janelas: JanelaAlerta[],
): Promise<void> {
  await AsyncStorage.setItem(chaveLocal(uid), JSON.stringify(janelas));

  try {
    await setDoc(
      doc(db, "users", uid),
      {
        janelasAlerta: janelas,
        updatedAt: new Date().toISOString(),
      },
      { merge: true },
    );
  } catch {
    return;
  }
}
