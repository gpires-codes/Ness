import type { Nodes, Root } from "mdast";
import remarkGfm from "remark-gfm";
import remarkParse from "remark-parse";
import remend from "remend";
import { unified, type PluggableList } from "unified";

/** Uma palavra, sem os símbolos em volta; a barra leva junto o seguinte. */
const WORD = /(?:\\\S?|[^\s\\*`"'()<>|[\]])+/g;
const PATH_START = /(?:^|[^\w])(?:[A-Za-z]:\\|\\\\\w)/;
/** Sem o `_`: `nome\_x` é o Markdown de `nome_x`. */
const PATH_INSIDE = /[\p{L}\d]\\\.?[\p{L}\d]/u;

/**
 * Os caminhos do Windows que o Markdown estragaria, por como ele os deixaria: a
 * barra some antes de um símbolo, e `ana\.ssh` viraria `ana.ssh`.
 */
function brokenPaths(source: string): Map<string, string> {
  const paths = new Map<string, string>();
  for (const line of source.split("\n")) {
    if (!line.includes("\\")) continue;
    // Depois de "C:\", as palavras seguintes podem ser do mesmo caminho.
    const start = line.search(PATH_START);
    for (const { 0: word, index } of line.matchAll(WORD)) {
      const isPath =
        PATH_INSIDE.test(word) ||
        (start !== -1 && index + word.length > start);
      const broken = word.replace(/\\([!-/:-@[-`{-~])/g, "$1");
      if (isPath && broken !== word) paths.set(broken, word);
    }
  }
  return paths;
}

/** Devolve aos caminhos do Windows as barras que o Markdown tirou. */
function keepPaths() {
  return (tree: Root, file: { value: unknown }) => {
    const paths = brokenPaths(String(file.value));
    if (paths.size === 0) return;
    // O mais comprido antes: um caminho pode ser o começo de outro.
    const broken = [...paths.keys()]
      .sort((a, b) => b.length - a.length)
      .map((path) => path.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&"));
    const pattern = new RegExp(broken.join("|"), "g");
    const fix = (node: Nodes) => {
      if (node.type === "text") {
        node.value = node.value.replace(
          pattern,
          (path) => paths.get(path) ?? path,
        );
      } else if ("children" in node) node.children.forEach(fix);
    };
    fix(tree);
  };
}

export const markdownPlugins: PluggableList = [
  // Um til só é de "umas ~5 horas", e não de texto riscado.
  [remarkGfm, { singleTilde: false }],
  keepPaths,
];

/** Fecha o que ainda está chegando, para os símbolos não piscarem na tela. */
export function completeMarkdown(text: string): string {
  const settled = text
    // Uma crase no fim pode ser o começo de um código.
    .replace(/(^|[^`\S]|[(*])`{1,2}$/, "$1")
    // Um nome entre colchetes pode ser de um link, com o endereço a caminho.
    .replace(/(^|[^\w\])])\[([^[\]\n]+)\]$/, "$1$2");
  return remend(settled, {
    linkMode: "text-only",
    pendingInlineMarkers: true,
    // Uma tag aparece como texto, e não some.
    htmlTags: false,
  });
}

const processor = unified().use(remarkParse).use(markdownPlugins);

function plain(node: Nodes): string {
  switch (node.type) {
    case "text":
    case "inlineCode":
    case "code":
    case "html":
      return node.value;
    case "break":
      return "\n";
    case "image":
    case "imageReference":
      return node.alt ?? "";
    case "root":
    case "blockquote":
      return node.children.map(plain).filter(Boolean).join("\n\n");
    case "list":
      return node.children
        .map((item, index) => {
          const number = (node.start ?? 1) + index;
          return `${node.ordered ? `${number}.` : "•"} ${plain(item)}`;
        })
        .join("\n");
    case "listItem":
    case "table":
      return node.children.map(plain).join("\n");
    case "tableRow":
      return node.children.map(plain).join(" · ");
    default:
      return "children" in node ? node.children.map(plain).join("") : "";
  }
}

/** Sem formatação e sem símbolos, para a ilha e as notificações. */
export function plainText(markdown: string): string {
  return plain(processor.runSync(processor.parse(markdown), markdown) as Root);
}
