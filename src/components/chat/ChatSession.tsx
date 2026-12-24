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
  actionOutcome,
  answerConfirmation,
  CONFIRMATION_EVENT,
  createChatConnection,
  getModels,
  resolveSelectedModel,
  RUNNING_ACTION_EVENT,
  type ChatModel,
  type ChatTurn,
} from "@/core/chat";
import {
  actionLabel,
  confirmationSchema,
  runningActionSchema,
  type Confirmation,
  type RunningAction,
} from "@/core/actions";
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
  /** Ação esperando a permissão do usuário. */
  confirmation: Confirmation | null;
  confirm: (id: string, approved: boolean) => Promise<void>;
  runningAction: RunningAction | null;
  /** Interrompe a resposta e a ação em andamento. */
  stop: () => void;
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
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
  const [runningAction, setRunningAction] = useState<RunningAction | null>(
    null,
  );
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const preferencesRef = useRef<KV | null>(null);
  const modelsRequestRef = useRef<Promise<string> | null>(null);

  const chat = useChat({
    connection: chatConnection,
    threadId,
    forwardedProps: { model },
    onCustomEvent: (type, data) => {
      if (type === CONFIRMATION_EVENT) {
        const result = confirmationSchema.safeParse(data);
        setConfirmError(null);
        if (result.success) setConfirmation(result.data);
        else console.error("Invalid confirmation event", result.error);
      } else if (type === RUNNING_ACTION_EVENT) {
        const result = runningActionSchema.safeParse(data);
        if (result.success) setRunningAction(result.data);
        else console.error("Invalid action event", result.error);
      }
    },
    onChunk: (chunk) => {
      if (chunk.type === "TOOL_CALL_RESULT") setRunningAction(null);
    },
  });
  // Os dois só existem enquanto a resposta que os criou está aberta.
  const pendingConfirmation = chat.isLoading ? confirmation : null;
  const currentAction = chat.isLoading ? runningAction : null;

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
                  const outcome = actionOutcome(part.output);
                  if (!outcome) return "";
                  return t(`chat.action.${outcome}`, {
                    action: actionLabel(part.name, t),
                  });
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
    setConfirmation(null);
    setRunningAction(null);
    await chat.sendMessage(content, { body: { model: selectedModel } });
  }

  async function confirm(id: string, approved: boolean) {
    if (pendingConfirmation?.id !== id) return;
    setConfirmation(null);
    setConfirmError(null);
    if (approved) {
      // Sem esperar a API avisar, a ilha passa direto do pedido para a ação.
      const { name, parameters } = pendingConfirmation;
      setRunningAction({ name, parameters, progress: null });
    }
    try {
      await answerConfirmation(id, approved);
    } catch (error: unknown) {
      // A API continua esperando: o pedido volta para tentar de novo.
      setRunningAction(null);
      setConfirmation((current) => current ?? pendingConfirmation);
      setConfirmError(messageOf(error));
    }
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
        error:
          modelError ??
          preferenceError ??
          (pendingConfirmation && confirmError) ??
          chat.error?.message,
        confirmation: pendingConfirmation,
        confirm,
        runningAction: currentAction,
        stop: chat.stop,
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
