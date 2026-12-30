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
  confirmationSchema,
  CONTROLLING,
  describePastAction,
  isControlling,
  runningActionSchema,
  type Confirmation,
  type RunningAction,
} from "@/core/actions";
import {
  ConversationsError,
  createConversationSaver,
  deleteConversation,
  listConversations,
  readConversation,
  wasInterrupted,
  type ConversationSummary,
} from "@/core/conversations";
import i18n from "@/core/i18n";
import { openKV, type KV } from "@/core/platform";
import { useSetting } from "@/core/settings/SettingsProvider";
import type { Run } from "@/core/runNotice";

const chatConnection = createChatConnection(`${API_BASE_URL}chat`, () =>
  i18n.t("chat.unknownError"),
);
const CHAT_PREFERENCES_FILE = "chat.json";
const SELECTED_MODEL_KEY = "selectedModel";

interface Conversation {
  id: string;
  /** Como foi salva; as mensagens novas ficam no `useChat`. */
  saved: UIMessage[];
  /** Nunca vai para o arquivo: some ao trocar de conversa ou sair. */
  anonymous: boolean;
}

interface ChatSession {
  /** As salvas, da mais recente para a mais antiga. */
  conversations: ConversationSummary[];
  conversationId: string;
  isAnonymous: boolean;
  messages: ChatTurn[];
  isLoading: boolean;
  error: string | undefined;
  /** Ainda carregando a lista ou uma conversa. */
  isOpening: boolean;
  /** Não deu para abrir, salvar ou apagar uma conversa. */
  storageError: string | undefined;
  /** Não faz nada durante uma resposta: a troca a interromperia. */
  newConversation: (options?: { anonymous: boolean }) => void;
  /** Também não faz nada durante uma resposta. */
  openConversation: (id: string) => void;
  /** Apaga de vez. Se for a aberta, começa outra. */
  removeConversation: (id: string) => void;
  /** Ação esperando a permissão do usuário. */
  confirmation: Confirmation | null;
  confirm: (id: string, approved: boolean) => Promise<void>;
  runningAction: RunningAction | null;
  /** A última resposta pedida desde que a conversa abriu, se não foi parada. */
  run: Run | null;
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

function emptyConversation(anonymous = false): Conversation {
  return { id: crypto.randomUUID(), saved: [], anonymous };
}

/** Fica acima das rotas para a conversa sobreviver à navegação. */
export function ChatSessionProvider({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const autonomy = useSetting<string>("autonomy");
  const search = useSetting<string>("search");
  const [conversation, setConversation] = useState(() => emptyConversation());
  const [isOpening, setIsOpening] = useState(true);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  /** Ao abrir ou apagar; some na próxima ação. */
  const [listError, setListError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  /** Mensagem que ainda não foi para o chat. */
  const [outgoing, setOutgoing] = useState<string | null>(null);
  /** Mudou desde que foi aberta: abrir não pode regravar o arquivo. */
  const changedRef = useRef(false);
  const [saver] = useState(() =>
    createConversationSaver({
      onSaved: (summary) => {
        setSaveError(null);
        setConversations((current) => [
          summary,
          ...current.filter(({ id }) => id !== summary.id),
        ]);
      },
      onError: (error) => {
        console.error(error);
        setSaveError(storageMessage(i18n.t("chat.saveError"), error));
      },
    }),
  );
  /**
   * A última mensagem enviada: quantas havia antes dela e se a resposta já
   * acabou. O `isLoading` não serve: no começo de um envio ele ainda está
   * desligado, com o erro da resposta anterior.
   */
  const [sent, setSent] = useState<{ start: number; isOver: boolean } | null>(
    null,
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
  /** Usou outro programa nesta resposta, e ainda pode dar mais um passo. */
  const [controlling, setControlling] = useState(false);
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
        if (result.success) {
          setRunningAction(result.data);
          if (isControlling(result.data)) setControlling(true);
        } else console.error("Invalid action event", result.error);
      }
    },
    onChunk: (chunk) => {
      if (chunk.type === "TOOL_CALL_RESULT") setRunningAction(null);
      // Começou a responder: os passos acabaram, ou voltam com o próximo.
      if (chunk.type === "TEXT_MESSAGE_START") setControlling(false);
    },
  });
  const isLoading = chat.isLoading || outgoing !== null;
  // Os dois só existem enquanto a resposta que os criou está aberta.
  const pendingConfirmation = chat.isLoading ? confirmation : null;
  const nextStep = controlling && !pendingConfirmation ? CONTROLLING : null;
  const currentAction = chat.isLoading ? (runningAction ?? nextStep) : null;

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
    async function openLast() {
      try {
        const list = await listConversations();
        if (!active) return;
        setConversations(list);
        if (list.length === 0) return;
        const [{ id }] = list;
        const saved = await readConversation(id);
        if (active) setConversation({ id, saved, anonymous: false });
      } catch (error: unknown) {
        // Fica a conversa vazia, com outro id: nada é gravado por cima.
        if (active) reportOpenError(error);
      } finally {
        if (active) setIsOpening(false);
      }
    }
    void openLast();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (conversation.anonymous || !changedRef.current) return;
    if (chat.messages.length === 0) return;
    saver.save(conversation.id, chat.messages, chat.isLoading);
  }, [conversation, chat.messages, chat.isLoading, saver]);

  const run = useMemo<Run | null>(
    () =>
      sent && {
        messages: chat.messages.slice(sent.start),
        isOver: sent.isOver,
        error: chat.error?.message,
      },
    [sent, chat.messages, chat.error],
  );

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
                    action: describePastAction(part.name, part.input, t),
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
    setControlling(false);
    setListError(null);
    changedRef.current = true;
    const current = { start: chat.messages.length, isOver: false };
    setSent(current);
    try {
      await chat.sendMessage(content, {
        body: {
          model: selectedModel,
          autonomy,
          search,
          anonymous: conversation.anonymous,
        },
      });
    } finally {
      // Se foi parada ou a conversa é outra, não há mais o que avisar.
      setSent((latest) =>
        latest === current ? { ...current, isOver: true } : latest,
      );
    }
  }

  useEffect(() => {
    // Enviar antes de a conversa abrir começaria outra, sem a anterior.
    if (isOpening || outgoing === null) return;
    deliver(outgoing).catch(console.error);
    // `deliver` é a desta renderização, já com a conversa aberta.
  }, [isOpening, outgoing]);

  function reportOpenError(error: unknown) {
    console.error(error);
    setListError(storageMessage(i18n.t("chat.openError"), error));
  }

  function showConversation(next: Conversation) {
    changedRef.current = false;
    setSent(null);
    setConversation(next);
  }

  function stop() {
    setSent(null);
    chat.stop();
  }

  function newConversation({ anonymous } = { anonymous: false }) {
    if (isLoading || isOpening) return;
    // Já está em uma vazia do mesmo tipo.
    const isEmpty = chat.messages.length === 0;
    if (isEmpty && anonymous === conversation.anonymous) return;
    setListError(null);
    showConversation(emptyConversation(anonymous));
  }

  async function openConversation(id: string) {
    if (isLoading || isOpening || id === conversation.id) return;
    setListError(null);
    setIsOpening(true);
    try {
      // Se a última gravação falhou, o arquivo está atrasado.
      const saved = saver.unsaved(id) ?? (await readConversation(id));
      showConversation({ id, saved, anonymous: false });
    } catch (error: unknown) {
      reportOpenError(error);
      // Um arquivo danificado sai da lista.
      await listConversations().then(setConversations).catch(console.error);
    } finally {
      setIsOpening(false);
    }
  }

  async function removeConversation(id: string) {
    const isCurrent = id === conversation.id;
    if (isCurrent && (isLoading || isOpening)) return;
    setListError(null);
    // Antes de apagar: uma mensagem enviada nesse meio-tempo já é da nova.
    if (isCurrent) showConversation(emptyConversation());
    try {
      await deleteConversation(id);
      saver.forget(id);
      setConversations((current) => current.filter((item) => item.id !== id));
    } catch (error: unknown) {
      console.error(error);
      setListError(storageMessage(i18n.t("conversations.removeError"), error));
    }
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
        conversations,
        conversationId: conversation.id,
        isAnonymous: conversation.anonymous,
        messages,
        isLoading,
        isOpening,
        storageError: saveError ?? listError ?? undefined,
        newConversation,
        openConversation: (id) => void openConversation(id),
        removeConversation: (id) => void removeConversation(id),
        error:
          modelError ??
          preferenceError ??
          (pendingConfirmation && confirmError) ??
          chat.error?.message,
        confirmation: pendingConfirmation,
        confirm,
        runningAction: currentAction,
        run,
        stop,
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
