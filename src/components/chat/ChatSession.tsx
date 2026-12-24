import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useTranslation } from "react-i18next";

import { useChat } from "@tanstack/ai-react";

import { API_BASE_URL } from "@/core/api";
import {
  createChatConnection,
  getModels,
  resolveSelectedModel,
  type ChatModel,
  type ChatTurn,
} from "@/core/chat";
import i18n from "@/core/i18n";
import { openKV, type KV } from "@/core/platform";

const chatConnection = createChatConnection(`${API_BASE_URL}chat`, () =>
  i18n.t("chat.unknownError"),
);
const CHAT_PREFERENCES_FILE = "chat.json";
const SELECTED_MODEL_KEY = "selectedModel";

interface ChatSession {
  messages: ChatTurn[];
  isLoading: boolean;
  error: string | undefined;
  models: ChatModel[];
  model: string;
  draft: string;
  setDraft: (draft: string) => void;
  loadModels: () => Promise<string>;
  selectModel: (model: string) => void;
  sendMessage: (text: string) => Promise<void>;
}

const ChatSessionCtx = createContext<ChatSession | null>(null);

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : i18n.t("chat.unknownError");
}

/** Fica acima das rotas para a conversa sobreviver à navegação. */
export function ChatSessionProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const [threadId] = useState(() => crypto.randomUUID());
  const [models, setModels] = useState<ChatModel[]>([]);
  const [model, setModel] = useState("");
  const [modelError, setModelError] = useState<string | null>(null);
  const [preferenceError, setPreferenceError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const preferencesRef = useRef<KV | null>(null);
  const modelsRequestRef = useRef<Promise<string> | null>(null);

  const chat = useChat({
    connection: chatConnection,
    threadId,
    forwardedProps: { model },
  });

  /**
   * Carrega uma vez só e devolve o modelo escolhido, ou "" se falhar; nesse
   * caso, a próxima chamada tenta de novo.
   */
  const loadModels = useCallback(() => {
    async function load() {
      try {
        const availableModels = await getModels("chat");
        let preferredModel: unknown;

        try {
          const preferences = await openKV(CHAT_PREFERENCES_FILE);
          preferencesRef.current = preferences;
          preferredModel = await preferences.get(SELECTED_MODEL_KEY);
        } catch (error: unknown) {
          setPreferenceError(messageOf(error));
        }

        setModels(availableModels);
        const selectedModel = resolveSelectedModel(
          availableModels,
          preferredModel,
        );
        setModel(selectedModel);
        setModelError(null);
        return selectedModel;
      } catch (error: unknown) {
        modelsRequestRef.current = null;
        setModelError(messageOf(error));
        return "";
      }
    }

    modelsRequestRef.current ??= load();
    return modelsRequestRef.current;
  }, []);

  const messages = useMemo<ChatTurn[]>(
    () =>
      chat.messages.flatMap((message) => {
        if (message.role !== "user" && message.role !== "assistant") return [];
        return [
          {
            id: message.id,
            role: message.role,
            content: message.parts
              .map((part) => {
                if (part.type === "text") return part.content;
                if (part.type === "tool-call") {
                  return t("chat.toolNotAvailable", { name: part.name });
                }
                return "";
              })
              .filter(Boolean)
              .join("\n\n"),
          },
        ];
      }),
    [chat.messages, t],
  );

  async function sendMessage(text: string) {
    const content = text.trim();
    if (!content || chat.isLoading) return;
    // A ilha pode enviar antes de a página do chat carregar os modelos.
    const selectedModel = model || (await loadModels());
    if (!selectedModel) {
      // Sem modelo não há envio; o texto fica no app, junto do erro.
      setDraft((current) => current || content);
      return;
    }
    await chat.sendMessage(content, { body: { model: selectedModel } });
  }

  function selectModel(selectedModel: string) {
    if (!models.some((option) => option.id === selectedModel)) return;

    setModel(selectedModel);
    preferencesRef.current
      ?.set(SELECTED_MODEL_KEY, selectedModel)
      .then(() => setPreferenceError(null))
      .catch((error: unknown) => setPreferenceError(messageOf(error)));
  }

  return (
    <ChatSessionCtx.Provider
      value={{
        messages,
        isLoading: chat.isLoading,
        error: modelError ?? preferenceError ?? chat.error?.message,
        models,
        model,
        draft,
        setDraft,
        loadModels,
        selectModel,
        sendMessage,
      }}
    >
      {children}
    </ChatSessionCtx.Provider>
  );
}

export function useChatSession(): ChatSession {
  const session = useContext(ChatSessionCtx);
  if (!session) throw new Error("useChatSession fora do <ChatSessionProvider>");
  return session;
}
