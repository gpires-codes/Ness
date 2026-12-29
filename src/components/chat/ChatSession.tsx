import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useTranslation } from "react-i18next";

import type { UIMessage } from "@tanstack/ai-client";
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
import {
  ConversationsError,
  createConversationSaver,
  listConversations,
  readConversation,
  wasInterrupted,
} from "@/core/conversations";
import i18n from "@/core/i18n";
import { openKV, type KV } from "@/core/platform";

const chatConnection = createChatConnection(`${API_BASE_URL}chat`, () =>
  i18n.t("chat.unknownError"),
);
const CHAT_PREFERENCES_FILE = "chat.json";
const SELECTED_MODEL_KEY = "selectedModel";

interface Conversation {
  id: string;
  /** Como foi salva; as mensagens novas ficam no `useChat`. */
  saved: UIMessage[];
}

interface ChatSession {
  conversationId: string;
  messages: ChatTurn[];
  isLoading: boolean;
  error: string | undefined;
  /** Ainda procurando a última conversa. */
  isOpening: boolean;
  /** Não deu para abrir ou salvar a conversa. */
  storageError: string | undefined;
  /** Não faz nada durante uma resposta: a troca a interromperia. */
  newConversation: () => void;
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
  sendMessage: (text: string) => void;
}

const ChatSessionCtx = createContext<ChatSession | null>(null);

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : i18n.t("chat.unknownError");
}

/** O que aconteceu e, se a API souber, por quê. */
function storageMessage(summary: string, error: unknown): string {
  const reason = error instanceof ConversationsError ? error.reason : null;
  return reason ? `${summary} ${reason}` : summary;
}

function emptyConversation(): Conversation {
  return { id: crypto.randomUUID(), saved: [] };
}

async function lastConversation(): Promise<Conversation> {
  const [last] = await listConversations();
  if (!last) return emptyConversation();
  return { id: last.id, saved: await readConversation(last.id) };
}

/** Fica acima das rotas para a conversa sobreviver à navegação. */
export function ChatSessionProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const [conversation, setConversation] = useState(emptyConversation);
  const [isOpening, setIsOpening] = useState(true);
  const [openError, setOpenError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  /** Mensagem que ainda não foi para o chat. */
  const [outgoing, setOutgoing] = useState<string | null>(null);
  /** A conversa que mudou desde que foi aberta: só ela precisa ser salva. */
  const changedConversationRef = useRef<string | null>(null);
  const [saveConversation] = useState(() =>
    createConversationSaver((error) => {
      if (error) console.error(error);
      setSaveError(
        error ? storageMessage(i18n.t("chat.saveError"), error) : null,
      );
    }),
  );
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
    threadId: conversation.id,
    initialMessages: conversation.saved,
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
  const isLoading = chat.isLoading || outgoing !== null;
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

  useEffect(() => {
    let active = true;
    lastConversation()
      .then((last) => {
        if (active) setConversation(last);
      })
      .catch((error: unknown) => {
        // Fica a conversa vazia, com outro id: nada é gravado por cima.
        console.error(error);
        if (active) {
          setOpenError(storageMessage(i18n.t("chat.openError"), error));
        }
      })
      .finally(() => {
        if (active) setIsOpening(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (changedConversationRef.current !== conversation.id) return;
    if (chat.messages.length === 0) return;
    saveConversation(conversation.id, chat.messages, chat.isLoading);
  }, [conversation.id, chat.messages, chat.isLoading, saveConversation]);

  const chatTurns = useMemo<ChatTurn[]>(
    () =>
      chat.messages.flatMap((message) => {
        if (message.role !== "user" && message.role !== "assistant") return [];
        return [
          {
            id: message.id,
            role: message.role,
            interrupted: wasInterrupted(message),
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
  // Aparece na hora, mesmo que a última conversa ainda esteja abrindo.
  const messages = useMemo<ChatTurn[]>(
    () =>
      outgoing === null
        ? chatTurns
        : [...chatTurns, { id: "outgoing", role: "user", content: outgoing }],
    [chatTurns, outgoing],
  );

  function sendMessage(text: string) {
    const content = text.trim();
    if (!content || isLoading) return;
    setOutgoing((current) => current ?? content);
  }

  async function deliver(content: string) {
    // A ilha pode enviar antes de a página do chat carregar os modelos.
    const selectedModel = model || (await loadModels());
    setOutgoing(null);
    if (!selectedModel) {
      // Sem modelo não há envio; o texto fica no app, junto do erro.
      setDraft((current) => current || content);
      return;
    }
    setConfirmation(null);
    setRunningAction(null);
    setOpenError(null);
    changedConversationRef.current = conversation.id;
    await chat.sendMessage(content, { body: { model: selectedModel } });
  }

  useEffect(() => {
    // Enviar antes de a conversa abrir começaria outra, sem a anterior.
    if (isOpening || outgoing === null) return;
    deliver(outgoing).catch(console.error);
    // `deliver` é a desta renderização, já com a conversa aberta.
  }, [isOpening, outgoing]);

  function newConversation() {
    if (isLoading || isOpening || chat.messages.length === 0) return;
    setConversation(emptyConversation());
    setOpenError(null);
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
        conversationId: conversation.id,
        messages,
        isLoading,
        isOpening,
        storageError: saveError ?? openError ?? undefined,
        newConversation,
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
