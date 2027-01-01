import {
  Bell,
  BrainCircuit,
  Globe,
  Monitor,
  RectangleEllipsis,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";

import {
  defineSettings,
  type SettingsSchema,
  type Values,
} from "@/core/settings/types";
import { NO_SOUND, WINDOWS_SOUND } from "@/core/sounds";

/** No automático, qualquer uma das chaves salvas pode ser a usada. */
const usesKeyOf = (service: string) => (values: Values) =>
  values.search === "auto" || values.search === service;

/**
 * ÚNICO arquivo de settings que muda de app pra app.
 * label/description/title são CHAVES de tradução (src/locales/*.json).
 * Texto cru também funciona (vira ele mesmo se a chave não existir).
 */
export const settingsSchema: SettingsSchema = defineSettings({
  version: 2,
  sections: [
    {
      id: "general",
      title: "settings.sections.general",
      icon: SlidersHorizontal,
      fields: [
        {
          key: "theme",
          type: "select",
          label: "settings.theme.label",
          default: "system",
          options: [
            { value: "system", label: "settings.theme.system" },
            { value: "light", label: "settings.theme.light" },
            { value: "dark", label: "settings.theme.dark" },
          ],
        },
        {
          key: "language",
          type: "select",
          label: "settings.language.label",
          default: "system",
          options: [
            { value: "system", label: "settings.language.system" },
            { value: "pt-BR", label: "Português (Brasil)" },
            { value: "en", label: "English" },
          ],
        },
      ],
    },
    {
      id: "autonomy",
      title: "settings.sections.autonomy",
      description: "settings.autonomyDescription",
      icon: ShieldCheck,
      fields: [
        {
          key: "autonomy",
          type: "select",
          label: "settings.autonomy.label",
          description: "settings.autonomy.description",
          default: "balanced",
          // Os mesmos valores de `actions/permission.py`, na API.
          options: [
            { value: "ask", label: "settings.autonomy.ask" },
            { value: "balanced", label: "settings.autonomy.balanced" },
            { value: "autonomous", label: "settings.autonomy.autonomous" },
          ],
        },
      ],
    },
    {
      id: "search",
      title: "settings.sections.search",
      description: "settings.searchDescription",
      icon: Globe,
      fields: [
        {
          key: "search",
          type: "select",
          label: "settings.search.label",
          default: "auto",
          // Os mesmos valores de `search/factory.py`, na API.
          options: [
            {
              value: "auto",
              label: "settings.search.auto",
              description: "settings.search.autoDescription",
            },
            {
              value: "tavily",
              label: "Tavily",
              description: "settings.search.tavilyDescription",
            },
            {
              value: "exa",
              label: "Exa",
              description: "settings.search.exaDescription",
            },
            {
              value: "brave",
              label: "Brave",
              description: "settings.search.braveDescription",
            },
            {
              value: "openai",
              label: "OpenAI",
              description: "settings.search.openaiDescription",
            },
            {
              value: "anthropic",
              label: "Anthropic",
              description: "settings.search.anthropicDescription",
            },
          ],
        },
        {
          key: "tavilykey",
          type: "secret",
          provider: "tavily",
          label: "settings.tavilykey.label",
          description: "settings.tavilykey.description",
          visibleIf: usesKeyOf("tavily"),
        },
        {
          key: "exakey",
          type: "secret",
          provider: "exa",
          label: "settings.exakey.label",
          description: "settings.exakey.description",
          visibleIf: usesKeyOf("exa"),
        },
        {
          key: "bravekey",
          type: "secret",
          provider: "brave",
          label: "settings.bravekey.label",
          description: "settings.bravekey.description",
          visibleIf: usesKeyOf("brave"),
        },
      ],
    },
    {
      id: "island",
      title: "settings.sections.island",
      description: "settings.islandDescription",
      icon: RectangleEllipsis,
      fields: [
        {
          key: "islandEnabled",
          type: "toggle",
          label: "settings.islandEnabled.label",
          default: true,
          platforms: ["desktop"],
        },
        {
          key: "islandTheme",
          type: "select",
          label: "settings.theme.label",
          default: "app",
          options: [
            { value: "app", label: "settings.islandTheme.app" },
            { value: "light", label: "settings.theme.light" },
            { value: "dark", label: "settings.theme.dark" },
            { value: "glass", label: "settings.islandTheme.glass" },
          ],
          platforms: ["desktop"],
          visibleIf: (values) => values.islandEnabled === true,
        },
        {
          key: "islandMedia",
          type: "toggle",
          label: "settings.islandMedia.label",
          description: "settings.islandMedia.description",
          default: true,
          platforms: ["desktop"],
          visibleIf: (values) => values.islandEnabled === true,
        },
      ],
    },
    {
      id: "notifications",
      title: "settings.sections.notifications",
      description: "settings.notificationsDescription",
      icon: Bell,
      fields: [
        {
          key: "reminderSound",
          type: "sound",
          label: "settings.reminderSound.label",
          description: "settings.reminderSound.description",
          tone: "reminder",
          default: WINDOWS_SOUND,
          platforms: ["desktop"],
        },
        {
          key: "reminderNotification",
          type: "toggle",
          label: "settings.reminderNotification.label",
          default: true,
          platforms: ["desktop"],
        },
        {
          key: "permissionSound",
          type: "sound",
          label: "settings.permissionSound.label",
          description: "settings.permissionSound.description",
          tone: "notification",
          default: WINDOWS_SOUND,
          platforms: ["desktop"],
        },
        {
          key: "permissionNotification",
          type: "toggle",
          label: "settings.permissionNotification.label",
          default: true,
          platforms: ["desktop"],
        },
        // Desligado: a ilha já mostra a resposta, e um som a cada uma cansa.
        {
          key: "replySound",
          type: "sound",
          label: "settings.replySound.label",
          description: "settings.replySound.description",
          tone: "notification",
          default: NO_SOUND,
          platforms: ["desktop"],
        },
        {
          key: "replyNotification",
          type: "toggle",
          label: "settings.replyNotification.label",
          default: false,
          platforms: ["desktop"],
        },
      ],
    },
    {
      id: "system",
      title: "settings.sections.system",
      icon: Monitor,
      fields: [
        {
          key: "autostart",
          type: "toggle",
          label: "settings.autostart.label",
          default: false,
          platforms: ["desktop"],
        },
        {
          key: "minimizeToTray",
          type: "toggle",
          label: "settings.minimizeToTray.label",
          default: true,
          description: "settings.minimizeToTray.description",
          platforms: ["desktop"],
        },
      ],
    },
    {
      id: "brain",
      title: "settings.sections.brain",
      description: "settings.secret.description",
      icon: BrainCircuit,
      fields: [
        {
          key: "openaikey",
          type: "secret",
          provider: "openai",
          label: "settings.openaikey.label",
        },
        {
          key: "anthropickey",
          type: "secret",
          provider: "anthropic",
          label: "settings.anthropickey.label",
        },
      ],
    },
  ],
});
