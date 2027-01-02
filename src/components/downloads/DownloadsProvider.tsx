import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import {
  removeDownload,
  watchDownloads,
  type Download,
} from "@/core/downloads";
import { isTauri } from "@/core/platform";

interface DownloadsSession {
  /** Em segundo plano, do mais antigo para o mais novo. */
  downloads: Download[];
  /** Não deu para cancelar ou dispensar. */
  failed: boolean;
  /** Cancela os que estão em andamento e dispensa os terminados. */
  remove: (...ids: string[]) => Promise<void>;
}

const DownloadsCtx = createContext<DownloadsSession | null>(null);

/** A dona dos downloads é a API; aqui fica só uma cópia do que ela envia. */
export function DownloadsProvider({ children }: { children: ReactNode }) {
  const [downloads, setDownloads] = useState<Download[]>([]);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!isTauri) return;
    const controller = new AbortController();
    void watchDownloads((current) => {
      setDownloads(current);
      setFailed(false);
    }, controller.signal);
    return () => controller.abort();
  }, []);

  /** A lista muda quando a API avisar, e não aqui. */
  async function remove(...ids: string[]) {
    setFailed(false);
    try {
      await Promise.all(ids.map(removeDownload));
    } catch (error: unknown) {
      console.error(error);
      setFailed(true);
    }
  }

  return (
    <DownloadsCtx.Provider value={{ downloads, failed, remove }}>
      {children}
    </DownloadsCtx.Provider>
  );
}

export function useDownloads(): DownloadsSession {
  const session = useContext(DownloadsCtx);
  if (!session) throw new Error("useDownloads fora do <DownloadsProvider>");
  return session;
}
