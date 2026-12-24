# Plano da Ness

Assistente de IA para o computador, com um chat e a **ilha**: uma janela pequena, sempre visível no topo da tela, inspirada na do iPhone, porém mais interativa. Ela mostra o que a Ness está fazendo e permite mandar mensagem sem abrir o app.

- **Situação:** ilha, ações com permissão e progresso, e instalador para Windows concluídos e na `main`.
- **Próximas fases sugeridas:** lembretes e timers; depois, salvar a conversa.
- **Forma de trabalho:** cada etapa vira um ou mais commits, e o usuário testa antes da próxima.

## Etapas

### 1. Protótipo da janela: concluída
- [x] Janela transparente, sempre no topo, fora da barra de tarefas, centralizada no monitor principal, sem roubar o foco ao abrir
- [x] Expande com clique; recolhe com `Esc`, clique fora ou clique em "Ness"
- [x] Temas dark, light e glass, trocados nas configurações desde a etapa 4
- [x] Animação sem piscar, inclusive no glass
- [x] Cliques ao lado da ilha recolhida passam para a janela de trás
- [x] Fechar a janela principal encerra o app (a ilha o manteria vivo)
- [x] A API encerra junto se o app for morto à força

### 2. Ligar à conversa: concluída
- [x] A janela principal envia o estado do chat à ilha por eventos do Tauri: parada, pensando, respondendo (com o texto), erro
- [x] A ilha envia de volta apenas "mande esta mensagem" e "abra o app"
- [x] A ilha pede o estado atual ao carregar, pois pode abrir ou recarregar depois da janela principal
- [x] Validar com zod o que chega pelos eventos
- [x] Criar `src-tauri/capabilities/island.json` só com as permissões necessárias. A ilha só pode ouvir e enviar eventos
- [x] Conferir se a conversa continua com a janela principal escondida na bandeja (o WebView2 pode desacelerar páginas ocultas). Continua: na bandeja ou minimizada, a página segue como visível e nada desacelera
- [x] Testes da troca de mensagens
- [x] Enviar pela ilha funciona sem a página do chat ter aberto: `sendMessage` carrega os modelos se preciso

### 3. Interface final: concluída
- [x] Recolhida: "Ness" parada, "Pensando…" ou começo da resposta, aviso curto de erro
- [x] Expandida: última resposta, campo de mensagem e botão para abrir o app
- [x] Erro: o clique abre a janela principal e a ilha volta a "Ness"; sem isso, não expandiria mais até a próxima mensagem
- [x] Conteúdo em formato de **cartão** (ícone, título, texto, progresso, botões), que as extensões vão usar depois
- [x] Textos em `src/locales/` (pt-BR e en)

### 4. Configurações: concluída
- [x] Seção "Ilha" em `src/app/settings.schema.ts`
- [x] Tema: igual ao app, claro, escuro, glass; aplicado na hora
- [x] Opção de desligar a ilha
- [x] Idioma igual ao do app
- [x] Remover os botões provisórios de tema
- [x] A ilha só **lê** as configurações: a janela principal as envia por evento, com o "igual ao app" já resolvido. O `SettingsProvider` grava o objeto inteiro, então duas janelas gravando se sobrescreveriam

### 5. Acabamento e testes: concluída
- [x] **Sumir quando houver algo em tela cheia** (jogo ou vídeo) e voltar depois. Vale só para o monitor da ilha
- [x] Mais de um monitor, escala diferente de 100% e troca de monitor com o app aberto. Escala testada pelo usuário; **falta testar** a troca do monitor principal
- [x] Bandeja: esconder, abrir e sair

### 6. Ações da Ness e cartões: concluída

Começar pela **confirmação**: é o caso mais útil e testa cartão, prioridade e botão que responde. As extensões vêm depois, com o mesmo cartão.

- [x] Ligar o Orchestrator ao chat
- [x] Campo `confirm` em `Action`: `auto` executa direto, `ask` pede permissão, `never` bloqueia
- [x] Confirmação na ilha e na janela principal, porque a ilha pode estar desligada. A resposta da Ness fica aberta esperando (`POST /chat/confirmations/{id}`), sem limite de tempo; fechar o app descarta o pedido
- [x] Primeira ação: `open_website`, que sempre pede permissão
- [x] Progresso das ações: a ação chama `report_progress(0 a 1)`, e o cartão mostra a porcentagem e o botão **Parar**, que interrompe a resposta inteira. Quem não sabe medir mostra só a faixa em movimento
- [x] Segunda ação: `download_file`, para a pasta Downloads. Sempre pede permissão, nunca substitui um arquivo nem o abre, e apaga o que baixou se for interrompida
- [x] Lista de cartões na ilha, já em ordem, com pontinhos. A janela principal monta os cartões; a ilha só mostra e devolve os cliques. Por enquanto há três: pedido de permissão, ação em andamento e conversa. As outras atividades entram na ordem quando existirem
- [x] Ícones das ações: baixar arquivo e abrir site. Uma ação sem ícone usa o da Ness
- [x] Validar com zod os cartões recebidos

Regras decididas:
- Cada atividade tem um cartão: quem o criou atualiza e remove quando termina.
- Caminho: ação ou extensão, janela principal (valida), ilha. O clique em um botão volta pelo mesmo caminho. A ilha não executa nada, e extensões enviam só dados, nunca código de tela.
- Prioridade: confirmação, ação da resposta atual (a conversa espera por ela), erro, conversa em andamento, outras atividades (da mais recente para a mais antiga). Sem nada ativo, "Ness".
- Expandida, mostra um cartão por vez, com pontinhos para trocar. O cartão não muda sozinho durante a leitura, só avisa que chegou outro. **Exceção:** um pedido de permissão aparece na hora, porque está esperando a pessoa.
- Um cartão novo **não expande a ilha sozinho**.

### 7. Versão instalável: concluída
- [x] API empacotada com PyInstaller (`ness-api/build_exe.py`), com o Python junto
- [x] O app abre e fecha a API em segundo plano, em uma porta livre. A API escolhe a porta e a anuncia na primeira linha da saída (`NESS_PORT=`); vale também no `tauri dev`
- [x] Uma só cópia aberta por vez no app instalado; o `tauri dev` pode rodar junto
- [x] Instalador: `npm run installer`. Sem assinatura (o Windows avisa) e sem atualização automática
- [x] Limite de resposta da Anthropic de 1024 para 8192
- [x] Instalador testado pelo usuário

### Fora desta versão
Arrastar a ilha, escolher o monitor, cartões de extensões, macOS e Linux.

## Decisões tomadas

**Produto**
- Sempre visível e discreta quando parada, exceto em tela cheia.
- Usa a **mesma conversa** da janela principal.
- Cantos de **8px iguais em todos os temas**, sem borda no dark e no light, sombra leve no glass.
- Windows primeiro.
- Ordem geral: ilha, depois ações da Ness (ligar o Orchestrator ao chat), depois extensões.

**Técnica**
- **A janela principal é a dona do chat** (`ChatSessionProvider`). A ilha é só uma visão remota, sem segundo `useChat` nem token da API.
- **Página separada** (`island.html`), fora das rotas. O layout de `__root.tsx` criaria outro ícone na bandeja e outro chat.
- **A janela da ilha nunca muda de tamanho** (380x150). Redimensionar um webview pisca. A animação é CSS, e um recorte (`SetWindowRgn`) libera os cliques em volta.
- **O desfoque fica em uma janela nativa atrás** ("pane"), animada pelo Rust em sincronia com o CSS, porque o efeito do Windows sempre preenche a janela inteira.

## Cuidados ao mexer
- Tamanhos e duração (160x32, 380x150, 280 ms) estão duplicados em `island.rs` e `island.css` e **precisam bater**. Aumentar a ilha exige mudar os dois.
- O Windows só recorta o desfoque com cantos de 8px (ou 4px).
- `hide_title_bar` evita que o Windows pinte uma barra de título branca sobre a ilha a cada troca de foco.
- `pane_proc` faz a pane parecer ativa; sem isso o desfoque vira cor sólida.
- Em `set_island_appearance` **a ordem importa**: ativar o desfoque e só depois desligar a moldura, o que mantém os 8px com a sombra leve.
- No glass, a página não pinta fundo com borda dura: apareceria um contorno durante a animação.
- A ilha usa `overflow-clip`, não `overflow-hidden`: com `hidden`, focar o campo rola o conteúdo e o "Ness" some e desce durante a animação.
- Para mostrar a ilha pelo Rust, usar `ShowWindow` com `SW_SHOWNOACTIVATE`; o `show()` do Tauri rouba o foco.
- `check_screen` roda a cada 500 ms na thread principal: corrige posição e tamanho e procura tela cheia. Precisa continuar leve.
- Tela cheia é a primeira janela comum, de frente para trás, que cobre o monitor inteiro. Janela maximizada com barra de título não conta (com a barra de tarefas oculta ela também cobre tudo), nem overlays, a área de trabalho ou janelas pequenas sempre no topo.
- No Windows 10 a ilha deve funcionar sem o desfoque (não testado).

## Arquivos

| Arquivo | Papel |
|---|---|
| `src-tauri/src/island.rs` | Janelas, posição, animação, recorte, desfoque, tela cheia; comandos `set_island_expanded` e `set_island_appearance` |
| `src-tauri/src/lib.rs` | Cria a ilha, registra os comandos, encerra o app com a janela principal |
| `src-tauri/Cargo.toml` | Crate `windows` |
| `island.html`, `vite.config.ts` | Segunda página do build |
| `src/island/main.tsx` | Entrada da página |
| `src/island/Island.tsx` | Componente da ilha e campo de mensagem |
| `src/components/chat/cards.ts` | Monta os cartões da conversa e do pedido de permissão |
| `src/island/panel.ts` | Qual cartão a ilha mostra e quais são novos |
| `src/island/CardView.tsx` | Desenho de um cartão qualquer |
| `src/island/island.css` | Tamanhos, temas e animação |
| `src-tauri/src/api_process.rs`, `ness-api/src/ness_api/main.py` | Encerramento da API junto com o app |

Ligação com a conversa:

| Arquivo | Papel |
|---|---|
| `src/core/island.ts` | Eventos e schemas da troca de mensagens; usado pelas duas páginas |
| `src/components/chat/IslandBridge.tsx` | Na janela principal: envia o estado e as configurações, e atende os pedidos da ilha |
| `src-tauri/capabilities/island.json` | Permissões da ilha |
| `src/components/chat/ChatSession.tsx` | Dono da conversa: `messages`, `isLoading`, `error`, `sendMessage` |
| `src/core/chat.ts` | Tipos do chat, `shouldShowThinkingLoader` e resposta às confirmações |
| `src/pages/__root.tsx` | Onde o `ChatSessionProvider` e o `IslandBridge` são montados |
| `src/app/settings.schema.ts` | Seção "Ilha" das configurações |
| `src/core/shell/showCurrentWindow.ts` | Mostra a janela principal; usado pela bandeja e pela ilha |

Atenção: os eventos do Tauri podem chegar fora de ordem. Por isso o estado vai um envio por vez (`createPublisher`).

## Comandos

```bash
npm run tauri dev                                  # app completo; sobe a API em uma porta livre
npx tsc --noEmit
npx vitest run
cd src-tauri && cargo test --lib && cargo fmt --check
cd ness-api && .venv/Scripts/python -m pytest -q
```

Com o `tauri dev` aberto, salvar um arquivo Rust reinicia o app e apaga a conversa.

## Pendências
- **Download bloqueia a conversa:** não dá para mandar outra mensagem até ele terminar.
- **API não volta sozinha:** se ela cair com o app aberto, é preciso reabrir a Ness.
- **Conversa não é salva:** fechar o app apaga tudo.
- **Instalador:** sem assinatura digital e sem atualização automática.
- **Falta testar:** troca do monitor principal, jogos em tela cheia exclusiva, Windows 10, outro computador e iniciar com o Windows.
- **Confirmação com a ilha desligada e o app na bandeja:** o pedido só é visto ao abrir o app.
