import { LucideIcon } from "lucide-react";

import type { Tone } from "@/core/sounds";

export type PlatformKind = "desktop" | "mobile";
export type Values = Record<string, unknown>;
export type Option = {
  value: string;
  label: string;
  /** Aparece no lugar da descrição do campo quando esta é a escolhida. */
  description?: string;
};

interface FieldBase {
  key: string;
  label: string;
  description?: string;
  /** Onde o campo aparece. Omitido = todas as plataformas. */
  platforms?: PlatformKind[];
  /** Esconde o campo dependendo de outros valores. */
  visibleIf?: (values: Values) => boolean;
}

export type ToggleField = FieldBase & { type: "toggle"; default: boolean };
export type TextField = FieldBase & {
  type: "text";
  default: string;
  placeholder?: string;
  maxLength?: number;
};
export type SecretProvider =
  "openai" | "anthropic" | "tavily" | "exa" | "brave";
export type SecretField = FieldBase & {
  type: "secret";
  provider: SecretProvider;
};
export type NumberField = FieldBase & {
  type: "number";
  default: number;
  min?: number;
  max?: number;
  step?: number;
};
export type SelectField = FieldBase & {
  type: "select";
  default: string;
  options: (string | Option)[];
};
export type PathField = FieldBase & {
  type: "path";
  default: string;
  directory?: boolean;
};
/** Um som do Windows ou um arquivo do usuário; ver `src/core/sounds.ts`. */
export type SoundField = FieldBase & {
  type: "sound";
  default: string;
  tone: Tone;
};

export type Field =
  | ToggleField
  | TextField
  | SecretField
  | NumberField
  | SelectField
  | PathField
  | SoundField;
export type PersistentField = Exclude<Field, SecretField>;

export interface Section {
  id: string;
  title: string;
  /** Texto abaixo do título, para o que vale para a seção inteira. */
  description?: string;
  icon?: LucideIcon;
  fields: readonly Field[];
}

export interface SettingsSchema {
  /** Sobe 1 sempre que mudar o formato das configs salvas. */
  version: number;
  sections: Section[];
  /** migrations[2] converte as configs da v1 para a v2, e assim por diante. */
  migrations?: Record<number, (old: Values) => Values>;
}

export function defineSettings<const T extends SettingsSchema>(schema: T): T {
  return schema;
}
