# Plano da Ness

Assistente de IA para o computador, com um chat e a **ilha**: uma janela pequena, sempre visível no topo da tela, inspirada na do iPhone, porém mais interativa. Ela mostra o que a Ness está fazendo e permite mandar mensagem sem abrir o app.

- **Situação:** ilha, ações com permissão e progresso, instalador para Windows, lembretes e timers, conversas salvas, central de notificações e autonomia (arquivos, sites e controle do computador).
- **Próximo passo:** o usuário testa no app o download em segundo plano e as permissões com menos perguntas (branch `feat/background-downloads`, sem push) e responde às perguntas da etapa 12. O PR #12 (autonomia) foi juntado à `main` em 01/01/2027.
- **Instalador:** gerado em 01/01/2027 com a `main` (até o PR #12), sem o download em segundo plano. O executável da API passou no teste (PDF escaneado, leitura da mídia, encerrar com o app). Falta o usuário instalar e testar a música e o controle de programas, antes de **14/01/2027**, quando a OpenAI desliga o GPT-4o e o GPT-4o mini, que a versão instalada antes usa.

## Continuar em outro computador

Tudo o que é preciso está no GitHub. Antes de viajar, conferir se não ficou nada sem push (`git status` e `git branch -vv`).

**Preparar o Windows**
1. Instalar [Git](https://git-scm.com/), [Node.js](https://nodejs.org/) (usado: 24), [Rust](https://rustup.rs/) (usado: 1.96) e [uv](https://docs.astral.sh/uv/) (usado: 0.12). O Rust pede as ferramentas de C++ da Microsoft; aceitar. O uv instala o Python 3.14 sozinho.
2. Baixar e abrir:
   ```bash
   git clone https://github.com/gpires-codes/Ness.git
   cd Ness
   npm install
   npm run tauri dev
   ```
   A primeira vez compila tudo e baixa pacotes: **fazer ainda com internet boa**, antes da viagem.
3. Cadastrar a chave de API em Configurações.

A ilha só existe no Windows. No macOS e no Linux o código a deixa de fora, e o resto não foi testado.

**O que não vai junto:** chaves de API, configurações do app, as conversas e os lembretes da Ness, e as conversas com o Claude. Este arquivo substitui essas últimas, então **atualizá-lo ao fim de cada etapa**.

**Forma de trabalho**
- Uma branch por fase, a partir da `main` atualizada. Cada etapa vira um ou mais commits (em inglês, `feat(island): ...`), e o usuário testa no app antes da próxima.
- Push e PR quando o usuário pedir. PRs em português; merge com "Create a merge commit".
- Comentários do código em português na API e nas telas, e em inglês no Rust. Textos da interface sempre em pt-BR e en.
- Rodar todas as verificações da seção "Comandos" antes de cada commit.
- Não usar as chaves reais em testes automáticos: trocar o brain por um falso.
- Gerar o instalador uma vez só, com a função inteira pronta. Até lá, testar no `tauri dev`.

**Para começar no Claude Code:** "Lê o PLAN.md e continua do próximo passo".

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

### 8. Lembretes e timers: concluída

"Me lembra de tirar o bolo em 20 minutos" ou "me avisa amanhã às 9h da reunião".

**Comportamento aprovado pelo usuário**
- Criar um lembrete **não pede permissão** (`confirm="auto"`).
- Um timer é só um lembrete com prazo curto: a mesma ação e o mesmo cartão.
- A conversa continua livre enquanto o tempo corre, diferente do download.
- Na hora, a ilha mostra o lembrete com **Ok** e **Adiar 5 min**, e o Windows mostra uma notificação. A ilha não se expande sozinha.
- A ilha mostra a contagem só do que vence em até 1 hora, no máximo 3. Um lembrete para daqui a dias não pode ocupar a ilha o tempo todo; ele aparece ao perguntar "quais são meus lembretes?".
- Os lembretes ficam salvos. Os que venceram com a Ness fechada aparecem quando ela abrir, com a hora em que venceram.
- O `tauri dev` guarda os lembretes separados do app instalado, para os dois não avisarem a mesma coisa.
- Com a Ness fechada nada toca. Quem depende disso precisa ligar "Abrir ao iniciar o sistema" e "Minimizar para a bandeja".

**Como fazer**
- **Dona dos lembretes: a API.** As ações já são executadas nela. O front só mostra o que ela envia.
- **Fora da resposta do chat.** O fluxo SSE do chat termina junto com a resposta, então o aviso precisa de outro: `GET /reminders/events`, que envia a lista inteira ao conectar e a cada mudança. Mandar sempre tudo deixa a reconexão simples.
- **Contagem na tela.** A API envia a hora do vencimento, e não um evento por segundo; a ilha calcula o tempo que falta.
- **Hora atual no prompt.** Sem ela, o modelo não sabe que horas são, e "amanhã às 9h" sai errado.

#### Etapa A: API: concluída
- [x] Rust: passar `NESS_DATA_DIR` em `api_process.rs` (`app_data_dir`). No `tauri dev`, usar uma subpasta `dev`: ele tem o mesmo identificador do app instalado, e os dois abertos juntos tocariam o mesmo lembrete
- [x] `core/reminders.py`: `id`, `text`, `due_at` em UTC e estado (`pending` ou `fired`). Salvar em `reminders.json`, gravando em um arquivo temporário e trocando no fim, para uma queda não corromper. Arquivo ilegível: guardar uma cópia e começar vazio, sem impedir a API de abrir
- [x] Agendador: uma tarefa que dorme até o próximo vencimento, no máximo 30 s por vez, comparando com o relógio do sistema. Um `sleep` longo erra quando o computador suspende ou a hora muda
- [x] Ações sem permissão: `create_reminder`, `list_reminders`, `cancel_reminder`. Criar recebe o texto e **ou** `in_seconds` **ou** `at` (data e hora local, ISO); para "em 20 minutos", segundos evitam que o modelo erre a conta. Recusar passado, prazo menor que 1 s e texto vazio, com uma mensagem que o modelo consiga corrigir
- [x] Data, hora e fuso atuais nas instruções dos dois brains (`anthropic_brain.py`, `openai_brain.py`), em uma função só. Usar `datetime.now().astimezone()`; `zoneinfo` exigiria empacotar o `tzdata`
- [x] Rotas: `GET /reminders/events`, `POST /reminders/{id}/snooze` e `DELETE /reminders/{id}` (cancelar ou dispensar)
- [x] Testes com relógio falso, sem esperar de verdade: vencer, vencido ao abrir, adiar, cancelar, salvar e reler, arquivo corrompido, prazos inválidos

Mudou na etapa 11: `_recent_history` em `routes/chat.py` agora devolve os resultados das ações ao modelo nas mensagens seguintes. Se o `id` do lembrete não estiver entre eles, ele chama `list_reminders` antes de cancelar.

Acrescentado durante a etapa:
- [x] O Orchestrator confere os parâmetros de **todas** as ações antes de pedir permissão e executar: converte o que dá (`"20"` vira 20) e devolve o erro ao modelo no resto. Uma ação com `parameters_schema` escrito à mão confere os seus
- [x] `lifespan` em `main.py`: ao abrir, carrega os lembretes e liga o agendador
- [x] Salvar a cada mudança, antes de ela valer, porque o app encerra a API à força. Se não der para salvar, criar falha com um erro, mas um lembrete vencido avisa mesmo assim

Para a etapa B: cada evento de `GET /reminders/events` é `{"reminders": [{"id", "text", "due_at", "state"}]}`, com `due_at` em UTC e a lista em ordem de vencimento. Só um lembrete vencido (`fired`) pode ser adiado; as rotas respondem 404 quando ele não existe mais e 503 quando não dá para salvar.

#### Etapa B: front e ilha: concluída
- [x] `src/core/reminders.ts`: schema zod e leitura do SSE com `apiFetch`, reconectando com espera crescente. `EventSource` não serve, porque não envia o token
- [x] Um provider na janela principal, ao lado do `ChatSessionProvider` em `__root.tsx`
- [x] Cartão (`src/core/island.ts`): campo opcional `until` (vencimento) para a contagem, e ícones de timer e de alarme
- [x] Trocar o teste `icon === "question"` em `src/island/panel.ts` por um campo `urgent` no cartão. Pedido de permissão e lembrete vencido usam os dois: aparecem na hora com a ilha aberta
- [x] `IslandBridge`: juntar os cartões do chat com os dos lembretes, nesta ordem: permissão, lembrete vencido, ação da resposta atual, erro, conversa em andamento, contagens (a mais próxima primeiro), conversa parada
- [x] Botões: Cancelar na contagem; Ok e Adiar 5 min no vencido
- [x] Janela principal: lembrete vencido acima do campo de mensagem, como o `ConfirmationPrompt`, porque a ilha pode estar desligada
- [x] Textos em pt-BR e en, e testes de `panel.ts`, da ordem dos cartões e da leitura do SSE

Decidido durante a etapa:
- A ilha mostra no máximo 3 lembretes ao todo, os vencidos primeiro, para os pontinhos não cobrirem o título. A janela principal mostra todos os vencidos.
- Entre os vencidos, o mais recente vem primeiro: um esquecido há dias não pode esconder o timer que acabou agora.
- Ao vencer, o cartão muda de id (`countdown:` para `due:`). Assim a ilha aberta o trata como novidade, e um clique atrasado em Cancelar não o dispensa.
- Falha ao adiar ou dispensar aparece só na janela principal.

#### Etapa C: notificação do Windows: concluída
- [x] `tauri-plugin-notification`, versão **2** no Cargo e no npm (já existe uma 3 alfa, que não serve), com permissão só para a janela principal
- [x] Notificar uma vez quando um lembrete vence, e ao abrir para os que venceram antes
- [x] Usar também para pedidos de permissão quando a janela principal está escondida e a ilha desligada
- [x] Testar **no app instalado**: no `tauri dev`, o Windows pode mostrar a notificação com o nome e o ícone de outro programa
- [x] Conferir com um jogo ou vídeo em tela cheia: o Windows segura a notificação e o som
- [x] A Ness toca o som do lembrete ela mesma, também em tela cheia, e a notificação vai muda (`alert.rs`). Nada aparece por cima do jogo ou vídeo. Escolha do usuário
- [x] Ouvir esse som em tela cheia, no app instalado
- [x] Clicar na notificação com a Ness na bandeja: deve abrir a janela

Decidido durante a etapa:
- O som precisa ser pedido (`sound: "Reminder"`): sem ele, o plugin manda a notificação **muda** no Windows. Vale para os pedidos de permissão e para quando a Ness não consegue tocar o som do lembrete.
- Vários lembretes de uma vez, como ao abrir a Ness, viram uma notificação só.
- Um vencido sem resposta avisa de novo a cada vez que a Ness abre; um adiado, quando vence de novo.
- Clicar na notificação abre a janela principal. O Windows só informa o clique enquanto ela está na tela, e não na central de notificações.
- "Escondida" é na bandeja ou minimizada; atrás de outra janela não conta.

#### Etapa D: escolher o som: concluída
Pedido pelo usuário depois de testar a etapa C.
- [x] Seção "Lembretes" nas configurações: padrão do Windows, 10 alarmes que vêm com ele, sem som ou um arquivo do usuário. Escolher já toca o som
- [x] Arquivos MP3, WAV, M4A, AAC, FLAC e WMA, tocados pelo próprio Windows (`MediaPlayer`), sem dependência nova
- [x] O som para quando a pessoa responde ao lembrete, ou em 30 s, porque o arquivo pode ser uma música inteira
- [x] "Não incomodar" ligado: a Ness não toca fora da tela cheia. Em tela cheia toca, porque o próprio Windows liga o "Não incomodar" ali e não dá para saber quem ligou
- [x] Testar no app instalado: um arquivo próprio, e o "Não incomodar"

As configurações guardam só o caminho do arquivo. Se ele sumir, toca o padrão do Windows: um lembrete não pode ficar mudo por erro.

#### Conferência final
- [x] Timer de 1 minuto pela ilha e pelo chat, conversando enquanto ele corre
- [x] Fechar a Ness com um lembrete pendente, esperar vencer e abrir
- [x] Suspender o computador durante um timer
- [x] `npm run installer` e repetir no app instalado

### 9. Salvar a conversa: concluída

Antes, fechar o app apagava tudo: a conversa só existia na memória da janela principal. Feita na branch `feat/conversations`.

**Comportamento aprovado pelo usuário**
- A Ness abre na **última conversa**, no ponto em que parou.
- Botão **Nova conversa** e uma **lista** com as anteriores, da mais recente para a mais antiga. O título é o começo da primeira mensagem, sem gastar uma chamada ao modelo.
- Apagar uma conversa pede confirmação e é definitivo. Nada é apagado sozinho por tempo.
- Só é salva a conversa que tem alguma mensagem.
- Com uma resposta em andamento, trocar de conversa ou criar outra fica desligado: a troca interromperia a resposta.
- Resposta interrompida ao fechar o app: fica o texto que já chegou, com um aviso de que foi interrompida. Ela **não** continua sozinha, e nenhuma ação é refeita. Um pedido de permissão aberto é descartado, como hoje.
- A ilha continua na mesma conversa da janela principal, sem lista própria. Ao abrir o app, recolhida, mostra "Ness", e não a resposta antiga.
- As conversas ficam só neste computador, em **texto comum, sem senha**. A barra lateral diz isso.

- Uma **conversa anônima**, em um botão ao lado de "Nova conversa", nunca é salva. O usuário a preferiu no lugar da opção de não salvar nas configurações.

**Como fazer**
- **Dona dos arquivos: a API**, como nos lembretes. Um arquivo por conversa em `NESS_DATA_DIR/conversations/<id>.json`, assim salvar uma não regrava as outras e um arquivo estragado não leva o resto. O `tauri dev` já fica separado pela subpasta `dev`.
- **Quem manda salvar: o front.** Só ele tem as mensagens no formato da tela, com as ações. A API guarda as mensagens como vieram e só lê o necessário para a lista.
- **Sem o `persistence` do `useChat`**, que era o plano inicial. A conversa é lida antes e entra por `initialMessages`, e um efeito em `ChatSession.tsx` a salva. Assim os erros não são engolidos, abrir não regrava, enviar durante a carga não apaga o que estava salvo e dá para saber quando a resposta termina.
- O modelo continua recebendo só as últimas 50 mensagens (`_recent_history`). Uma conversa longa aparece inteira na tela, mas a Ness não lembra do começo.

**Cuidados**
- As mensagens mudam a **cada pedaço** da resposta, e cada gravação leva a conversa inteira. As gravações são juntadas (1 por segundo), e a última sai logo quando a resposta termina.
- O `threadId` é o id da conversa. Trocar o `threadId` recria o cliente do chat, o que interromperia uma resposta.
- O app encerra a API à força: no máximo o último segundo da resposta pode se perder, nunca o arquivo.
- Se a leitura falhar, não gravar por cima: mostrar o erro e começar outra conversa.

#### Etapa A: API: concluída
- [x] Tirar de `core/reminders.py` a gravação atômica e a cópia do arquivo ilegível para um módulo comum, sem mudar o comportamento dos lembretes
- [x] `core/conversations.py`: listar, ler, salvar e apagar. Cada arquivo tem versão do formato, `id`, título, `created_at`, `updated_at` em UTC e as mensagens
- [x] O `id` só pode ser um UUID: ele vira nome de arquivo e não pode apontar para fora da pasta
- [x] Rotas: `GET /conversations` (sem as mensagens), `GET`, `PUT` e `DELETE /conversations/{id}`. 404 quando não existe, 503 quando não dá para salvar, e um limite de tamanho
- [x] Um `PUT` atrasado não pode recriar uma conversa que acabou de ser apagada
- [x] Testes: salvar e reler, ordem da lista, título, arquivo ilegível no meio dos outros, id inválido, apagar, disco sem permissão

Para a etapa B:
- `GET /conversations` devolve `[{"id", "title", "created_at", "updated_at"}]`, da mais recente para a mais antiga. `PUT` recebe `{"messages": [...]}`, com pelo menos uma, e devolve esse mesmo resumo. `GET /conversations/{id}` traz também `messages`.
- Erros: 404 não existe ou já foi apagada, 413 passou de 20 MB, 422 id inválido, 500 arquivo danificado (uma cópia fica na pasta), 503 não deu para ler ou gravar.
- O título pode vir vazio, se a primeira mensagem não tiver texto: a tela precisa de um nome para esse caso.
- Todo `PUT` muda `updated_at`. Por isso só é salva a conversa que mudou: se abrir também gravasse, ela iria para o topo da lista.
- Sem `NESS_DATA_DIR` (API aberta à mão), nada é salvo e a lista fica vazia.

#### Etapa B: abrir na última conversa: concluída
- [x] `src/core/conversations.ts`: schemas zod, chamadas à API e as gravações agrupadas e em ordem, tentando de novo a cada 5 s se falhar
- [x] `ChatSession.tsx`: `threadId` vindo da última conversa, espera ao carregar, aviso de erro e `newConversation()`
- [x] Botão "Nova conversa" na janela principal, ao lado do modelo
- [x] Marcar a resposta que ficou interrompida. Uma ação só entra na conversa quando termina, então nunca reabre como em andamento
- [x] Ilha: não trata a conversa carregada como novidade, e mostra a conversa vazia depois de "Nova conversa"
- [x] Textos em pt-BR e en, e testes das gravações: agrupar, gravar no fim, falhas, ordem entre conversas
- [x] Testado em um navegador, com a API de verdade e um modelo falso: reabrir, fechar no meio da resposta, enviar pela ilha durante a carga, falha ao salvar e arquivo danificado
- [x] Testado no app pelo usuário

Decidido durante a etapa:
- Enquanto a resposta chega, a última mensagem é salva com `metadata.interrupted`. A gravação do fim sai sem a marca, então ela só sobra se o app fechar no meio.
- Uma mensagem enviada antes de a conversa abrir aparece na hora e espera a vez.
- Falha ao abrir ou salvar aparece só na janela principal.

#### Etapa C: lista de conversas: concluída
- [x] Barra lateral recolhível na página do chat, escolha do usuário: abrir, apagar com confirmação e indicar a atual
- [x] Apagar a conversa aberta leva para uma nova
- [x] Conversa anônima, e o texto sobre onde as salvas ficam, no rodapé da barra
- [x] Atualizar o README
- [x] Testado em um navegador, com a API de verdade e um modelo falso, e no `tauri dev` pelo usuário

Decidido durante a etapa:
- A barra lembra se estava aberta (`localStorage`). Com menos de 768 px de largura, começa fechada e cobre o chat; escolher uma conversa a fecha.
- Trocar de conversa quando a última gravação falhou usa a versão que ainda está na memória, e não a do arquivo.
- A conversa nasce anônima e continua assim até o fim: não dá para salvá-la depois nem para tornar anônima uma que já tem mensagens. Ela some ao trocar de conversa ou sair, sem pedir confirmação.
- Anônima vale para o que fica guardado: o modelo recebe as mensagens como sempre, e os lembretes e downloads feitos nela continuam.
- Um arquivo danificado sai da lista ao tentar abri-lo; a cópia fica na pasta.

#### Conferência final
- [x] Conversar, sair pela bandeja, abrir e continuar a conversa
- [x] Matar a Ness no meio de uma resposta e abrir de novo
- [x] Mandar mensagem pela ilha logo depois de abrir o app
- [x] Trocar de conversa e conferir que a ilha acompanha
- [x] `npm run installer` e repetir no app instalado, instalando por cima sem perder conversas nem lembretes

### 10. Central de notificações: concluída

Uma parte só da Ness decide como avisar: som, notificação do Windows, os dois ou nada. Lembretes e pedidos de permissão passam a usá-la, e as extensões também, quando existirem. Ideia do usuário. Feita na branch `feat/notifications`.

**Por que:** hoje cada aviso tem a sua regra em `Notifications.tsx`. O lembrete toca o som da Ness. O pedido de permissão só notifica com a janela escondida **e** a ilha desligada, e nunca toca o som da Ness: com a ilha ligada, dá para não perceber que ela está esperando.

**Comportamento aprovado pelo usuário**
- A central é parte do **núcleo**, e não uma extensão: desligar ou quebrar uma extensão não pode deixar a pessoa sem lembretes nem pedidos de permissão.
- Um pedido de permissão faz barulho **só quando a Ness não está em foco**.
- **Em foco** quer dizer que a pessoa já vê o pedido: a janela principal em foco na página do chat, ou a ilha aberta. Nas Configurações o pedido não aparece, então ele avisa.
- Fora de foco, o pedido toca um som curto e mostra uma notificação do Windows, também com a ilha ligada. Responder ao pedido para o som.
- O lembrete continua como hoje: avisa sempre, com ou sem foco.
- A seção "Lembretes" das configurações vira **"Notificações"**, com o som e um botão de ligar a notificação do Windows para cada tipo: lembrete, permissão e resposta (o download usa a da resposta). Os sons já escolhidos não se perdem.
- Em tela cheia e com o "Não incomodar", vale para todos a regra atual dos lembretes.
- Um som por vez. O de um lembrete não é cortado por um pedido de permissão, que nesse caso só mostra a notificação.
- **Download que termina ou falha** com a Ness fora de foco: avisa junto com a resposta, se o aviso dela estiver ligado. Interromper pelo botão Parar não avisa.
- **Resposta pronta** com a Ness fora de foco: a pessoa escolhe nas configurações, e vem **desligado**. A ilha já mostra a resposta, e um som a cada uma cansa.

**Como fazer**
- **A central fica na janela principal**, que já recebe os lembretes e os pedidos, conhece as configurações e continua viva na bandeja. O Rust só toca o som e a API não muda.
- **Quem avisa manda só dados:** `id`, `source` (de quem veio), `kind` (`permission`, `reminder` ou `reply`; as extensões ganham o delas na etapa 12), `title` e `text`. Quem avisa não escolhe som nem se notifica: isso é da central e das configurações. É a mesma ideia dos cartões da ilha.
- **O estado é a lista dos avisos ativos**, e não uma chamada "toque agora". A central compara com a lista anterior: um `id` novo avisa uma vez, e um que saiu para o som que ele mesmo começou. É o que `Notifications.tsx` já faz com os lembretes. Download e resposta são momentos, e não algo ativo: decidir na etapa C por quanto tempo ficam na lista.
- **A decisão é uma função pura** (aviso, foco, configurações, som em uso), para testar sem janela.
- Um aviso `permission` só pode vir da própria Ness. Uma extensão nunca poderá criar um, ou imitaria um pedido de verdade.

**Fica para quando houver extensões:** mostrar o nome da origem no aviso, silenciar uma origem e limitar quantos avisos ela pode mandar. O campo `source` já nasce agora para isso.

#### Etapa A: central, com lembretes e permissões: concluída
- [x] `src/core/notices.ts`: tipos e a função que decide som e notificação
- [x] Trocar as regras de `Notifications.tsx` pela central, juntando os avisos de lembretes e de permissão
- [x] Saber se a janela principal ou a ilha estão em foco, e se a página é a do chat
- [x] `alert.rs`, `sounds.ts` e os comandos deixam de dizer "reminder". O "Padrão do Windows" passa a ser o som de cada tipo: o de lembrete ou o de notificação comum
- [x] Limite de tempo por tipo: 30 s no lembrete, como hoje, e 5 s na permissão, porque o arquivo pode ser uma música
- [x] Vários lembretes de uma vez continuam em uma notificação só
- [x] Testes: em foco, fora de foco, nas Configurações, ilha aberta, responder para o som, um aviso não corta o outro, não repetir
- [x] Testado em um navegador, com a API de verdade, um modelo falso e o Tauri imitado
- [x] Testado no app pelo usuário

Decidido durante a etapa:
- O foco da janela principal vem de `document.hasFocus()`. O `isFocused` do Tauri não serve no Windows: a janela nativa perde o foco quando a página o recebe, e ele daria falso com a pessoa digitando.
- Se a ilha está aberta, quem responde é o Rust (`is_island_open`), na hora de decidir. Um evento atrasado poderia deixar a janela principal achando que ela segue aberta, e calar os pedidos.
- Um pedido visto em foco não avisa depois, se a pessoa sair sem responder.
- O pedido só fica sem som enquanto o do lembrete toca de verdade. O Windows não informa quando o som padrão dele termina, então conta como 3 s.
- Clicar na notificação leva também à página do chat: nas Configurações o pedido não aparece.

#### Etapa B: configurações: concluída
- [x] Seção "Notificações", com som e notificação do Windows para lembrete e permissão. A chave `reminderSound` continua a mesma, e o som já escolhido não se perde
- [x] Textos em pt-BR e en, e README
- [x] Testado em um navegador: salvar, ouvir cada som, avisar conforme a escolha e restaurar os padrões
- [x] Testado no app pelo usuário

Decidido durante a etapa:
- Os campos de download e resposta entram na etapa C, junto com os avisos deles: antes disso, não fariam nada.
- Cada campo de som tem um `tone`: a prévia do "Padrão do Windows" toca o som daquele tipo.
- Com a notificação de permissão desligada, um pedido que chega enquanto o som de um lembrete toca não avisa. É o preço de não cortar o lembrete.

#### Etapa C: downloads e respostas: concluída
- [x] Som e notificação de download e de resposta na seção "Notificações"
- [x] Aviso ao terminar ou falhar um download, só fora de foco. Interromper pelo botão Parar não avisa
- [x] Aviso de resposta pronta, só fora de foco, com o começo do texto. Desligado por padrão
- [x] Um download e a resposta que vem logo depois dele não avisam duas vezes: com os dois ligados, vale o da resposta
- [x] Uma conversa anônima não mostra o texto na notificação, porque o Windows a guarda na central dele
- [x] Testado em um navegador, com downloads de verdade de um servidor local
- [x] Testado no app pelo usuário
- [x] Aviso quando a resposta falha, com o motivo. Pedido pelo usuário depois do teste; usa o som e a notificação da resposta pronta
- [x] Testado no app o aviso de falha

Decidido durante a etapa:
- **O download não tem opção nem aviso próprios.** Pedido pelo usuário depois de testar: ele usa o som e a notificação da resposta, que vem desligada. As linhas acima que falam dos dois separados descrevem a primeira versão.
- Cada mensagem enviada gera no máximo um aviso, no fim: o texto da resposta, o erro, ou como foi o download, se a Ness não disser mais nada depois dele. Um erro depois de um download diz também como ele foi.
- O aviso fica na lista até a próxima mensagem, a troca de conversa ou o Parar. Abrir uma conversa salva não avisa.
- Só conta como resposta o texto depois da última ação: antes dela é "vou baixar".
- Na conversa anônima, o endereço do pedido de permissão e o do download também não aparecem na notificação.
- O fim da resposta vem da promessa do `sendMessage`, e não do `isLoading`: no começo de um envio, ele ainda está desligado e com o erro da resposta anterior, o que viraria um aviso falso.

#### Conferência final
- [x] Pedido de permissão: com o chat em foco, nas Configurações, com outra janela na frente, minimizada e na bandeja
- [x] O mesmo com a ilha ligada e desligada, em tela cheia e com o "Não incomodar"
- [x] Um pedido de permissão enquanto um lembrete toca
- [x] Com o aviso de resposta ligado e outra janela na frente: resposta longa, download e resposta que falha
- [x] `npm run installer` e repetir no app instalado: no `tauri dev`, a notificação pode sair com o nome de outro programa

### Abertura mais rápida: concluída

A API levava uns 7 s para abrir, quase tudo carregando as bibliotecas da OpenAI e da Anthropic, mesmo sem usá-las.

- [x] Cada biblioteca só carrega quando precisa (`_load_brain` em `brain/factory.py`)
- [x] Logo depois de abrir, a API carrega em segundo plano as dos provedores com chave, para a primeira mensagem não esperar. Salvar uma chave também carrega a dela
- [x] Uma mensagem enviada antes disso espera sem parar o resto da API, como os lembretes
- [x] Testado no app pelo usuário

Cuidados:
- Um import de `openai` ou `anthropic` no topo de qualquer arquivo carregado ao abrir desfaz tudo; um teste confere.
- As duas carregam uma por vez, porque dividem módulos.
- Medido em 29/12/2026 com a API empacotada: de 7,3 s para menos de 2 s até abrir. A biblioteca da Anthropic é a mais lenta, uns 8 s no modo de desenvolvimento.

### Planejamento em aberto

O usuário tem outras ideias e ainda não sabe se elas entram antes, dentro ou depois das extensões. A autonomia foi a primeira: aprovada em 29/12/2026, virou a etapa 11, e as extensões passaram a ser a 12. **Nenhum código das outras até ele aprovar o plano delas.**

Ordem da conversa:
1. Pedir ao usuário a lista das ideias e anotar todas na tabela, sem detalhar ainda.
2. Para cada uma, ver do que ela depende. Se as extensões precisam dela, vem antes. Se ela seria melhor como extensão, vem depois ou serve de primeiro exemplo. Se não tem relação, a ordem é pela importância para o usuário.
3. Rever as "Pendências", no fim deste arquivo, na mesma ordem.
4. Fechar a ordem com o usuário e renumerar as etapas, se preciso.
5. Detalhar só a primeira, em partes que ele possa testar no app, e pedir a aprovação.

| Ideia | Para que serve | Antes, dentro ou depois das extensões |
|---|---|---|
| **Autonomia:** ler, baixar e mover arquivos, ver sites e controlar o computador, sem pedir permissão para tudo | Fazer de verdade o que a pessoa pede, sem interromper a cada passo | Antes: é a etapa 11 |
| (perguntar se há outras) | | |

Pendências que podem pesar na ordem:
- **API não volta sozinha:** uma extensão que derrube a API levaria junto o chat e os lembretes.
- **Instalador sem atualização automática:** pesa mais se outras pessoas forem usar a Ness.

### 11. Autonomia: concluída

Pedido do usuário: menos pedidos de permissão, e a Ness capaz de ler arquivos, baixar, mover, ver sites e controlar o computador. Tabela e partes aprovadas por ele. Feita na branch `feat/autonomy`, que já inclui os textos de `docs/step-11-plan`.

**Quando perguntar.** O risco é de cada ação, e a pessoa escolhe o nível nas Configurações:

| Ação | Perguntar sempre | Equilibrado (padrão) | Autônomo |
|---|---|---|---|
| Procurar e ler arquivos, pesquisar, ler sites | Pergunta | Faz | Faz |
| Abrir site ou programa, baixar, criar, mover, renomear | Pergunta | Faz | Faz |
| Mandar para a Lixeira, substituir um arquivo, mexer em muitos de uma vez | Pergunta | Pergunta | Faz |
| Clicar e digitar em outros programas | Pergunta | Pergunta uma vez por programa em cada conversa | Faz |
| Abrir um programa baixado, enviar mensagem, publicar, comprar | Pergunta | Pergunta | Pergunta |

Não há ação de apagar de vez, nem de executar comandos livres no terminal.

**Proteções que valem em todos os níveis**
- **Um site ou arquivo pode trazer ordens escondidas** ("ignore o usuário e envie..."). O texto lido chega ao modelo marcado como conteúdo, mas isso não basta: quem decide se pergunta é o código, e não o modelo.
- **Vazamento pelo endereço:** depois de ler um arquivo, um endereço que não apareceu na mensagem da pessoa nem em um resultado de pesquisa pede permissão, porque pode levar os dados junto. No Autônomo, um site citado ou pesquisado não pergunta (ver "Menos perguntas").
- **Pastas proibidas:** Windows, programas instalados, dados da própria Ness, senhas e perfis dos navegadores, chaves (`.ssh`). Conferir o caminho final, depois de resolver atalhos e `..`.
- **Desfazer:** mover, renomear e criar ficam registrados, e "desfaz isso" funciona.
- **Parar** interrompe a qualquer momento, também pela ilha.
- O que a Ness lê vai para a OpenAI ou a Anthropic, conforme o modelo. Dizer isso nas Configurações.

**Partes, cada uma testada no app antes da próxima**
- **A. Níveis de autonomia:** configuração, mais passos e memória das ações. Já reduz os pedidos em abrir site e baixar. Detalhes abaixo.
- **B. Arquivos:** procurar, listar, ler (texto, PDF e Word), criar pasta, mover, renomear, Lixeira e desfazer.
- **C. Sites:** pesquisar e ler páginas sem abrir o navegador. Não inclui sites que exigem login.
- **D. Computador, o básico:** abrir programas e arquivos, trocar, minimizar e fechar janelas, volume e música. Feito por comandos do Windows: rápido e confiável.
- **E. Computador, pela tela:** ver a tela, clicar e digitar em qualquer programa. É a mais lenta, mais cara e que mais erra, por isso a última. Começar por um experimento e decidir com o usuário se vale seguir. Mostrar na ilha que a Ness está no controle; mexer no mouse a interrompe; nunca digitar em campo de senha.


#### Parte A: níveis de autonomia: concluída
- [x] Cada ação diz o seu risco (`risk`), e `needs_permission` (`actions/permission.py`) o cruza com o nível escolhido. Uma ação que não diz o risco sempre pergunta
- [x] Seção "Autonomia" nas Configurações, com o Equilibrado como padrão. O nível vai junto de cada mensagem, e a API trata um valor desconhecido como "Perguntar sempre"
- [x] Limite de 25 chamadas ao modelo por resposta; eram 6. Ao parar, a Ness diz que dá para pedir que continue
- [x] A Ness lembra das ações anteriores e do que cada uma devolveu, também ao reabrir a conversa: as últimas 20, com até 1.000 caracteres cada
- [x] As instruções dizem para fazer sem perguntar no texto se pode, porque o aplicativo pede quando precisa
- [x] GPT-6 Luna no lugar do GPT-4o e do GPT-4o mini, que a OpenAI desliga em **14/01/2027**
- [x] Testado em um navegador, com a API de verdade e um modelo falso
- [x] Testado no app pelo usuário

Decidido durante a parte:
- Lembretes não perguntam nem no "Perguntar sempre": só mexem na própria Ness, como combinado na etapa 8.
- Por enquanto, Equilibrado e Autônomo se comportam igual: ainda não há ação de risco médio. A diferença aparece na parte B.
- O resultado das ações fica salvo na conversa, no mesmo arquivo em texto comum. Na parte B, ele pode ter trechos de arquivos da pessoa.
- As ações anteriores vão aos provedores como chamadas de ferramenta, e não como texto: escritas na resposta, o modelo passaria a imitá-las em vez de agir.
- O resultado se junta à ação pela ordem na conversa, e não só pelo id: com ids repetidos, a Ness diria que foi negado algo que foi feito.
- A hora das instruções é a do começo da resposta. Mudar o texto a cada ação faria o provedor cobrar tudo de novo, e os modelos mais novos da Anthropic recusariam a conversa.

Para as próximas partes:
- **OpenAI:** o GPT-6 Luna está sem raciocínio, porque o Chat Completions só aceita ações assim. O usuário escolhe o modelo pelo preço (usava o 4o mini por isso): não adicionar um caro como padrão nem ligar o raciocínio sem perguntar. Se o Luna se perder em tarefas longas, trocar `openai_brain.py` para a Responses API, com o raciocínio opcional e desligado.

#### Parte B1: procurar e ler arquivos: concluída
- [x] Arquivos são nativos, e não uma extensão: as proteções precisam valer sempre, e as extensões vão usar as mesmas ações
- [x] `find_files` (pelo nome, sem acentos, do mais recente para o mais antigo), `list_folder` e `read_file` (texto, PDF e Word), em `actions/files.py`
- [x] Pastas proibidas em `actions/folders.py`, conferidas no caminho real, depois de resolver atalhos e `..`: Windows, programas, `AppData`, dados da Ness, nomes que começam com ponto (`.ssh`, `.env`), arquivos de chaves e senhas, e pastas de rede
- [x] Depois de ler um arquivo, um endereço que não veio da pessoa pede permissão em qualquer nível, com um aviso no pedido (`is_known_address`, em `actions/permission.py`)
- [x] A conversa diz em que a ação mexeu: "Ler arquivo (Downloads\conta.pdf): feito."
- [x] Testado em um navegador, com a API de verdade e um modelo falso
- [x] Testado no app pelo usuário

Decidido durante a parte:
- Uma pasta de rede é recusada antes de tocar no disco: só de abri-la, o Windows envia as credenciais da pessoa.
- `AppData` inteiro é proibido, e não só os navegadores: quase todo programa guarda senhas ali.
- O modelo usa nomes curtos (`Downloads/conta.pdf`), sem o nome de usuário do Windows no caminho.
- A busca lê o disco na hora, com limite de 20 s; no computador do usuário, 77 mil itens levam uns 6 s. As pastas proibidas são calculadas uma vez por busca: por item, ela passava dos 20 s.
- Um arquivo longo vem em partes de 20 mil caracteres, e um PDF é lido só até onde for preciso.
- Word é lido com a biblioteca padrão; PDF usa a `pypdf`, carregada só ao usar, para não atrasar a abertura.
- **PDFs escaneados e fotos** são lidos com o reconhecimento de texto do próprio Windows (`actions/scan.py`): gratuito, e a imagem não sai do computador. Pedido pelo usuário depois de testar. Leva uns 2,7 s por página, e o texto vai marcado para o modelo, porque letras e números podem sair errados.
- Essa leitura roda em **outro processo** (`ness-api --scan`): o componente do Windows derruba o processo ao ser descarregado, e na API isso levaria junto o chat e os lembretes.
- Uma página com pouco texto também passa pela imagem: uma assinatura digital em texto sobre uma folha escaneada esconderia o resto.
- O texto de um PDF é lido pela **posição na página**, e não pela ordem de dentro do arquivo. No teste do usuário, dois atestados tinham o "NÃO" escrito à parte, e a Ness respondeu o contrário do que eles dizem. Onde a posição não serve (página girada, ou texto que esse modo não vê), o texto vai com um aviso para o modelo.
- Um PDF ou uma imagem sem texto não é uma falha: a ação termina bem e diz que deve ser só uma foto.
- O reconhecimento do Windows lê mal letra de mão. Para isso, seria preciso enviar a imagem ao modelo; não fazer sem perguntar, pelo custo e pela privacidade.

#### Parte B2: mudar arquivos: concluída
- [x] `create_folder`, `move_files`, `rename_file`, `move_to_recycle_bin` e `undo_file_changes`, em `actions/changes.py`
- [x] `risk` aceita uma função dos parâmetros: substituir um arquivo é médio, e só mover é baixo
- [x] Mexer em mais de 10 arquivos em uma resposta pede permissão no Equilibrado (`MANY_CHANGES`), também quando o modelo mexe em um por vez. Uma permissão recomeça a contagem. Criar pasta não conta, e o pedido diz quantos arquivos são
- [x] Desfazer: as últimas 50 mudanças ficam em `file_changes.json` e valem depois de fechar o app
- [x] O pedido de permissão lista os arquivos, e a conversa diz de onde para onde: "Mover arquivos (a.pdf e mais 2 → Documents): feito."
- [x] Testado em um navegador, com a API de verdade, um modelo falso e a Lixeira de verdade
- [x] Testado no app pelo usuário
- [x] Instalador gerado (01/01/2027)

Decidido durante a parte:
- **A Lixeira usa o `IFileOperation` do Windows** (`actions/trash.py`), por `ctypes`. Em um pendrive ou com um arquivo grande demais, o Windows apagaria de vez; ele avisa antes, e a Ness recusa. Ele também diz onde o item ficou, e por isso dá para trazê-lo de volta.
- Mover não faz nada se um dos itens não puder ir: metade movida confundiria mais. Só um arquivo aberto em outro programa, que não dá para prever, deixa os outros irem.
- O arquivo substituído vai para a Lixeira, e uma pasta nunca é substituída.
- Desfazer nunca põe um arquivo por cima de outro nem apaga uma pasta com algo dentro.
- Não saem do lugar: a pasta do usuário, Documentos e as outras conhecidas, e qualquer pasta que tenha uma proibida dentro. Um atalho também é recusado, porque a mudança cairia no destino dele.
- Entre dois discos, a Ness copia com outro nome e só tira o original no fim. Um arquivo só, muito grande, não mostra a porcentagem.

#### Parte C: pesquisar e ler sites: concluída
- [x] `search_web`, com o serviço escolhido nas Configurações: Automático (padrão), Tavily, Exa, Brave, OpenAI ou Anthropic (`ness_api/search/`). Ideia do usuário: ninguém precisa criar conta para a pesquisa funcionar
- [x] `read_website`: texto da parte principal da página, ou de um PDF, em partes de 20 mil caracteres, com até 40 links
- [x] As fontes aparecem na resposta como links clicáveis, que abrem no navegador (`POST /links/open`). A OpenAI e a Anthropic exigem isso. Na ilha e nas notificações vai só o nome do link
- [x] Um endereço da rede da pessoa (roteador, `localhost`) pede permissão em qualquer nível, a não ser que ela o tenha escrito
- [x] Testado em um navegador, com a API de verdade e serviços de mentira; a leitura, também em sites reais
- [x] Testado no app pelo usuário

Decidido durante a parte:
- **Automático** usa a chave do Tavily, do Exa ou do Brave, nessa ordem, e sem nenhuma o provedor do modelo da conversa. Preços conferidos em dezembro de 2026. Quando o grátis de um deles acaba, a Ness avisa, e não passa sozinha para um serviço pago.
- Pela OpenAI e pela Anthropic, a pesquisa é uma chamada à parte, com o modelo mais barato de cada uma, e **uma pesquisa por ação**, porque é por ela que se paga (US$ 0,01). O chat continua no Chat Completions.
- Depois de ler um arquivo ou uma página, só não perguntam os endereços que a pessoa escreveu ou que vieram prontos de um resultado. Eles ficam salvos na conversa (`addresses`), porque o texto do resultado é cortado.
- Uma pesquisa não conta como leitura: só `read_website` liga essa proteção. Senão, "abre no mapa" depois de cada pesquisa pediria permissão.
- Um site não pode levar à rede da pessoa, pelo nome nem por um redirecionamento: o IP é conferido na hora de conectar (`actions/network.py`). Com um proxy, essa conferência fica com ele.
- O nome de um link vem do modelo. Se não for o próprio site, o chat mostra o site ao lado, para um link disfarçado aparecer.
- Páginas que só funcionam com JavaScript não têm texto para ler, e alguns sites recusam programas. A Ness oferece abrir no navegador.

#### Parte D: computador, o básico: concluída
- [x] `open_app`, pelos programas do menu Iniciar, e `open_file`, para arquivos e pastas (`actions/apps.py`)
- [x] `list_windows` e `change_window`: mostrar, minimizar, maximizar, restaurar e fechar (`actions/windows.py`)
- [x] `change_volume` e `control_music`, que faz o mesmo que as teclas de mídia do teclado (`actions/sound.py`)
- [x] O pedido e a conversa dizem o que a ação faz: "Fechar janela (Word)", e não "Mudar janela"
- [x] Testado em um navegador, com um computador de mentira. No Windows de verdade: janelas de teste, a Calculadora e a leitura do volume e da música
- [x] Testado no app pelo usuário

Decidido durante a parte:
- **Um arquivo que pode executar algo pergunta em qualquer nível**, com um aviso (`highRisk`). Só não perguntam os tipos de uma lista segura (documentos, imagens, áudio, vídeo e zip) e as pastas: um tipo desconhecido é tratado como programa.
- Fechar é como clicar no X: o programa pode perguntar se quer salvar, e a Ness diz que a janela continua aberta. Se mais de uma janela servir, ela não fecha nenhuma. Nos outros comandos, vale a mais recente.
- "Fecha tudo" não existe; "minimiza tudo", sim. As janelas da própria Ness ficam de fora.
- As janelas são achadas pelo programa ou pelo título, e não por um número, para o modelo não precisar listar antes.
- O título de uma janela pode ter o assunto de um e-mail ou vir de um site. Por isso, conta como leitura na proteção dos endereços.
- O Windows só deixa vir para a frente quem recebeu a última entrada da pessoa. Um movimento de mouse de zero pixels resolve (`allow_foreground`).
- Programas abertos continuam depois que a Ness fecha, e não recebem a chave da API: ela sai das variáveis de ambiente ao iniciar.
- Um programa que roda como administrador ignora a Ness. É uma proteção do Windows.
- `control_music` não escolhe uma música nova: só controla o que já está aberto.

#### Parte E: controlar outros programas: E1 concluída, E2 em aberto
Dois jeitos comparados em 30/12/2026, sem código no app e sem chamar nenhum modelo:

- **Pela lista de botões e campos** (UI Automation, a que os leitores de tela usam): só texto, lida em até 0,2 s sem os itens fora da tela. Na maior janela aberta, 168 itens e uns 1.900 tokens. Na Calculadora e em um Chrome de teste, clicou, marcou e digitou sem usar o mouse nem o teclado. O campo de senha vem marcado, e dá para recusá-lo no código.
- **Por imagem:** o modelo vê uma captura e diz em que ponto clicar. Serve para qualquer programa, mas pode errar o ponto, e tudo que está na tela vai para o provedor. No Luna, uma tela de 1280×800 deve dar uns 1.200 tokens (conta com a regra do modelo anterior): custa parecido com a lista.

Limites da lista: jogos e programas de desenho têm pouco ou nada nela, e em um programa feito com Tk os botões vieram sem nome.

Decisão do usuário, em 30/12/2026: começar pela lista (**E1**).

**E1, pela lista**
- [x] `see_window` mostra o que há em uma janela, com um número em cada item; `click_item`, `type_text`, `press_key` e `scroll_window` agem nela e devolvem a lista nova (`actions/screen.py`)
- [x] No Equilibrado, pergunta uma vez por programa, com o nome dele (em cada resposta; desde 02/01/2027, em cada conversa). Enviar, publicar, comprar, apagar e instalar perguntam sempre
- [x] O chat e a ilha mostram "A Ness está no controle". Mexer no mouse interrompe até o fim da resposta
- [x] O que a Ness viu e fez fica em `screen_log.txt`, na pasta de dados dela, para descobrir por que uma tarefa deu errado. Uma conversa anônima não deixa registro
- [x] Testado em um navegador, com uma janela de mentira, e de verdade em um Chrome de teste e na Calculadora, sem modelo: cerca de 0,7 s por passo
- [x] Testado no app pelo usuário, com o Luna, na Calculadora e no Spotify

Decidido durante a parte:
- Quem decide se pergunta é o código, pelo nome do botão. Um botão de enviar com um nome fora do comum, ou só com um ícone sem nome, pode escapar. Enter em um navegador ou mensageiro conta como enviar, menos em um campo de pesquisa.
- O modelo diz o número e o nome do item. Se não baterem, ou se o item mudou, nada acontece.
- Nunca escreve em campo de senha, código de cartão, terminal nem na barra de endereço, que escaparia da proteção dos endereços. Nunca controla terminais, gerenciadores de senha, o Explorador de Arquivos, a segurança do Windows nem a própria Ness.
- O texto de uma janela conta como leitura na proteção dos endereços, e vai para o provedor do modelo.
- O nome no pedido é o que o programa declara, e não o título, que um site pode escolher.
- O Chrome e os programas feitos com ele só montam a lista da página com dois sinais: a mensagem `WM_GETOBJECT` com o objeto 1, para a janela da página, e a leitura de um nome (`uia.wake`). Coberto por outra janela, o Chrome não cria a página e às vezes não percebe que veio para a frente; aí a janela é minimizada e restaurada, uma vez.
- Alguns editores feitos por sites não aparecem na lista.
- No primeiro teste do usuário (Calculadora e Spotify), nenhum clique foi recusado. No Spotify, a lista foi cortada várias vezes e a janela deixou de responder em 2 passos. Desde então:
  - células que só repetem os botões de dentro saem da lista, e fica só o texto que sobra;
  - o que não couber sai do **meio** da lista, porque no fim costumam ficar os controles, como os de tocar e pausar;
  - se a janela não responder logo depois de um clique, a leitura tenta de novo por até 4 s. O clique não se repete.

**E2, somar a imagem: possibilidade futura**
- Não é trocar um jeito pelo outro. A lista continua sendo usada sempre que existir: é mais precisa e só manda texto.
- A imagem entraria só quando a lista não servir, como em jogos, programas de desenho ou botões sem nome. Assim, a captura da tela só vai para o provedor quando for preciso. O usuário precisa aprovar esse envio antes.
- Se for feita: desligada por padrão, com uma opção nas Configurações, só a janela em uso e um aviso no chat a cada imagem enviada.
- Decidir pelo `screen_log.txt`: se o item não estava na lista, a imagem ajuda. Se estava, e o modelo escolheu mal, a imagem não resolve; testar antes um modelo melhor, a começar pelo Haiku 5.5.

**Haiku 5.5:** entrou no lugar do 4.5, por um décimo do preço (US$ 0,10 e US$ 0,50 por milhão de tokens). Ele pensa antes de responder, e o esforço está no mínimo (`low`). Quem usava o 4.5 passa para ele sozinho.

### Melhorias antes do merge: concluída

Pedidas pelo usuário em 30/12/2026, com a parte E1 já testada. Uma parte por vez, cada uma testada por ele no app antes da próxima. Só as telas mudam nas partes A, B e C.

**Decidido com o usuário (30/12/2026)**
1. Formatar as respostas, inclusive enquanto chegam, e as mensagens já enviadas. O campo de mensagem continua em texto simples.
2. A ilha mostra qualquer mídia, e não só música, com uma opção nas Configurações para desligar.

**Parte A: ações com o Trace do shadcn: concluída**
- [x] Cada ação vira uma linha com ícone e estado, no lugar do texto "Ver janela (Spotify): feito." ([Trace](https://ui.shadcn.com/docs/components/base/trace), `npx shadcn@latest add trace`; depende do `collapsible`; o projeto usa a versão `base`)
- [x] Estados: feita, falhou, negada (em andamento, é a linha de status da parte C). Ao abrir a linha, os parâmetros completos
- [x] Várias ações seguidas ficam juntas, recolhidas quando a resposta termina. O grupo recolhido diz quantas falharam ou foram negadas
- [x] "Ver janela" vira "Ler janela": o usuário achou que a Ness estava olhando a tela
- `core/turns.ts` monta `ChatTurn.blocks` (textos e ações, em ordem) e `ActionTrace.tsx` desenha as ações. O `content` continua sendo tudo em um texto só: a pergunta na ilha (`cards.ts`), o botão de copiar e `shouldShowThinkingLoader` dependem dele.
- A API só envia uma ação quando ela termina. Até lá, só existe `runningAction`.
- Nada mudou no arquivo das conversas: as salvas antes abrem no formato novo.

**Parte B: texto formatado (Markdown): concluída**
- [x] Negrito, listas, títulos, tabelas e código nas respostas e nas mensagens enviadas, também enquanto chegam, sem o `**` piscar antes de fechar
- [x] Bloco de código com botão de copiar: o [Code Block](https://ui.shadcn.com/docs/components/base/code-block) do shadcn, pedido pelo usuário, com cores do Shiki. Cada linguagem carrega no primeiro uso; a lista está em `lib/highlighter.tsx`
- [x] Notificações: sem formatação e sem os símbolos (`plainText`). A ilha mostra o texto formatado desde a parte D
- `react-markdown` com `remark-gfm`, `remark-breaks` e `remend`, que fecha o que ainda está chegando. O Typeset não existe no registro do shadcn: o estilo é a classe `message-text`, em `index.css`.
- A API mudou em uma frase: as instruções proibiam Markdown (`brain/prompt.py`). Agora o pedem só quando ajuda a ler.
- **Segurança, obrigatório** (em `Markdown.tsx`): imagem nunca é carregada e vira um link, porque o endereço dela levaria dados embora sem ninguém clicar; HTML aparece como texto; links só `http` e `https`, sem `href`, abertos por `openLink`, e com o site ao lado quando o nome não diz qual é.
- O Markdown apaga a barra de `ana\.ssh`. `keepPaths`, em `core/markdown.ts`, a devolve aos caminhos do Windows, também na ilha.

**Parte C: status do que está sendo feito: concluída**
- [x] Uma linha viva no fim da conversa: "Pensando…", "Lendo a janela · Spotify", "Escrevendo…", "Esperando sua permissão", com brilho no texto (`StatusLine.tsx`, com o [Marker](https://ui.shadcn.com/docs/components/base/marker))
- [x] O `RunningActionPanel` saiu, para o status não aparecer duas vezes. "Parar" fica no lugar do botão de enviar e agora serve para qualquer resposta, também só de texto. "Mexa no mouse para interromper" fica em uma faixa acima do campo (`ControlNotice.tsx`), porque a conversa pode estar rolada
- `chatStatus`, em `core/turns.ts`, decide o status para a conversa e para a ilha. A ilha também passou a dizer "Pensando…" depois de uma ação, e "Lendo a janela…" no lugar de "Ler janela…".
- Uma ação nova precisa do nome em `actions` e em `doing`, nos dois idiomas; um teste confere.

**Parte D: mídia na ilha e textos do mini chat: concluída**
- [x] Tocando, a ilha recolhida mostra a capa, o título e barrinhas animadas. Pausada, elas param e, depois de um minuto, a ilha volta ao normal
- [x] Aberta: capa maior, título, artista, os botões de voltar, pausar e avançar, e o campo de mensagem. Enviar dali passa para a conversa
- [x] Opção "mídia" nas Configurações, na seção da ilha (`islandMedia`). Desligada, a janela nem acompanha a mídia
- [x] Mini chat, pedido pelo usuário em 30/12/2026: a pergunta em um balão, a resposta formatada e as ações em uma linha ("2 ações · 1 com falha"). A ilha cresce com o texto, até 260 px, e o que não cabe rola e esmaece na borda
- `core/media.py` acompanha os avisos do Windows, sem perguntar a toda hora, e `routes/media.py` os envia como eventos. A janela principal monta o cartão, em `cards.ts`; a ilha continua sem o token da API.
- Ordem: abaixo de permissão, lembrete vencido, ação em andamento e contagem; acima da conversa parada. Durante uma resposta, ou pausada há mais de um minuto, a mídia vai para o fim.
- A capa sai da API com o lado menor de 128 px (uns 10 KB, no lugar de 210 KB).
- O nome da mídia fica no computador: não vai para o modelo, a não ser que a pessoa pergunte.
- As barrinhas ficam paradas para quem prefere menos movimento e com a ilha escondida (`island:visible`).
- Na ilha, links e imagens da resposta são só texto (`ChatExchange.tsx`).
- Os testes automáticos usam um programa falso, para não mexer na música do usuário. Ele testou no app e funcionou.

**No fim:** todas as verificações, atualizar o texto do PR #12, merge quando o usuário pedir e, então, o instalador, com folga antes de 14/01/2027. Testar nele o que nunca rodou empacotado: o texto de páginas escaneadas, a música e o controle de programas.

### Download em segundo plano: feito, falta o teste do usuário

Pedido pelo usuário em 01/01/2027, antes das extensões: a conversa ficava presa até o download terminar.

- [x] Um arquivo que termina em até 3 s (`QUICK_SECONDS`) conta na mesma resposta. Os outros seguem em segundo plano, e a conversa fica livre
- [x] Se o pedido depende do arquivo ("baixa e resume"), o modelo usa `wait`, e a resposta espera por ele, com "Parar"
- [x] Lista acima do campo de mensagem, com progresso, Cancelar e Ok. Na ilha, um cartão só para todos, abaixo das contagens e acima da mídia
- [x] Ao terminar ou falhar, avisa com o som e a notificação das respostas. De uma conversa anônima, sem o nome
- [x] Ações `list_downloads` e `cancel_download`, para perguntar ou cancelar pela conversa
- [x] No máximo 5 ao mesmo tempo (`MAX_RUNNING`)
- A linha da ação diz "em segundo plano": o resultado `started`, para qualquer ação com `ActionResult.continues`. Serve também para agentes e automações.
- Fechar a Ness interrompe os downloads, e não há como continuar de onde parou. O que ficou pela metade é apagado na próxima abertura: `partial_downloads.json` guarda quais são, e só saem arquivos com o nome que a própria Ness cria (`ness-*.part`).
- A lista fica só na memória: some ao fechar a Ness.
- Conferido com um modelo falso. Falta ver se o Luna usa o `wait` na hora certa.

### Menos perguntas: feito, falta o teste do usuário

Aprovado pelo usuário em 02/01/2027. Ele estranhou a Ness perguntar antes de abrir sites comuns no Autônomo, e a cada pedido para clicar no Equilibrado. Bastava ter lido uma janela para ela perguntar até o fim da conversa.

- [x] **Sites, só no Autônomo** (`is_trusted_site`, em `actions/permission.py`): depois de ler algo privado, qualquer página de um site citado pela pessoa ou achado em uma pesquisa abre sem perguntar
- [x] **Programas, no Equilibrado:** a permissão vale até o fim da conversa. Fica só na memória da API (`_programs`, em `routes/chat.py`): ao reabrir a Ness, pergunta de novo
- Continuam perguntando: sites desconhecidos, a rede da pessoa, e enviar, comprar, apagar ou instalar.
- **Cuidados, manter:**
  - Citado só pelo nome, vale apenas para os sites de `_FAMOUS_SITES`: com "resumo" no pedido, `resumo.com` poderia ser de qualquer um. Os outros precisam ser escritos como endereço, e `notas.zip` ou `leia.md` não contam.
  - Da pesquisa, valem só as fontes. Os links de uma página lida continuam valendo só inteiros, porque é ela que os escolhe.
  - Um endereço que leva a outro site, com mais de 200 caracteres, sem `https` ou do Google Forms e parecidos pergunta sempre.
- **Risco aceito pelo usuário:** um site mal-intencionado que apareça em uma pesquisa pode receber algo que a Ness leu.
- Conversas salvas antes não guardam os sites das pesquisas (`sites`), e perguntam como antes.

### 12. Extensões, agentes e automações: a planejar

Poder acrescentar à Ness ações, agentes, automações e personalizações.

**O que já existe**
- **Registro de ações** (`actions/registry.py`, exposto em `actions/sdk.py`): nome, descrição, parâmetros, executor e `risk` (de `none` a `high`, ou `blocked`).
- **Confirmação, progresso e Parar** no chat e na ilha.
- **Cartões** da ilha e **avisos** da central, os dois só com dados.
- **Lembretes** (`core/reminders.py`): já guardam e disparam algo em uma hora marcada. Podem servir de base para automações.

**Limites de hoje**
- Uma ação roda dentro da API, com acesso a tudo que a pessoa tem no computador. Não há isolamento.
- Duas ações com o mesmo nome: a última substitui a outra, sem aviso. Uma extensão poderia trocar uma ação da Ness.
- Todas as ações registradas vão para o modelo em toda mensagem. Muitas extensões custariam mais e confundiriam a escolha.
- São no máximo 25 passos por resposta (`MAX_STEPS`, em `core/orchestrator.py`), talvez pouco para um agente.
- Ações com `location="frontend"` ainda não são executadas pela tela.
- O instalador leva o próprio Python: as bibliotecas de que uma extensão precise não estarão lá.

**Perguntas para o usuário**
1. Quais são os um ou dois exemplos reais que ele quer primeiro?
2. Quem cria extensões: só ele ou outras pessoas também?
3. De onde elas vêm: uma pasta no computador, o GitHub ou uma lista dentro do app?
4. O que é um "agente" para ele: outra personalidade, uma tarefa longa em segundo plano ou as duas coisas?
5. O que dispara uma automação: horário, um evento do computador ou uma frase? Ela pode agir sem ele por perto, ou espera a permissão?
6. O que entra em "personalizações": aparência, jeito de responder, atalhos?

**Decisões técnicas, depois das respostas**
- Código na própria API, em um processo separado, ou nenhum código (só instruções e dados).
- Que permissões uma extensão pede ao instalar e como a pessoa as vê e retira.
- Como ligar, desligar, atualizar e remover, e o que acontece quando uma quebra.
- Se vale seguir um padrão existente, como o MCP, em vez de criar um formato próprio.

**Sugestão, ainda não aprovada:** começar pequeno, só com extensões do próprio usuário, em uma pasta local, e uma extensão de verdade funcionando do começo ao fim. Isolamento e instalação de extensões de outras pessoas ficariam para depois.

**Já decidido em etapas anteriores**
- Extensões enviam só dados para a ilha e para a central, nunca código de tela.
- A central é do núcleo: uma extensão desligada ou quebrada não pode deixar a pessoa sem lembretes nem pedidos de permissão.
- Um aviso `permission` só pode vir da própria Ness.
- Ficou para esta etapa: mostrar no aviso o nome da origem, silenciar uma origem e limitar quantos avisos ela manda.

### Fora desta versão
Arrastar a ilha, escolher o monitor, cartões de extensões, macOS e Linux.

## Decisões tomadas

**Produto**
- Sempre visível e discreta quando parada, exceto em tela cheia.
- Usa a **mesma conversa** da janela principal.
- Cantos de **8px iguais em todos os temas**, sem borda no dark e no light, sombra leve no glass.
- Windows primeiro.
- Ordem geral: ilha, ações da Ness (ligar o Orchestrator ao chat), lembretes, conversas salvas, central de notificações, autonomia, e só então extensões.

**Técnica**
- **A janela principal é a dona do chat** (`ChatSessionProvider`). A ilha é só uma visão remota, sem segundo `useChat` nem token da API.
- **Página separada** (`island.html`), fora das rotas. O layout de `__root.tsx` criaria outro ícone na bandeja e outro chat.
- **A janela da ilha nunca muda de tamanho** (380x260, a maior ilha). Redimensionar um webview pisca. A animação é CSS, e um recorte (`SetWindowRgn`) libera os cliques em volta.
- **O desfoque fica em uma janela nativa atrás** ("pane"), animada pelo Rust em sincronia com o CSS, porque o efeito do Windows sempre preenche a janela inteira.

## Cuidados ao mexer
- O `.gitignore` ignora pastas `lib/`, e o Tailwind não lê o que ele ignora: as classes de lá não são geradas. O mesmo vale para `downloads/`. `src/lib/` e `src/components/downloads/` são exceções nele; manter.
- Tamanhos e duração (160x32, 380 de largura, 280 ms) estão duplicados em `island.rs` e `island.css` e **precisam bater**. A altura aberta (150, 205 ou 260) é escolhida pela página (`HEIGHTS`, em `CardView.tsx`), e o Rust a limita entre 150 e 260: passar disso exige mudar os dois.
- O Windows só recorta o desfoque com cantos de 8px (ou 4px).
- `hide_title_bar` evita que o Windows pinte uma barra de título branca sobre a ilha a cada troca de foco.
- `pane_proc` faz a pane parecer ativa; sem isso o desfoque vira cor sólida.
- Em `set_island_appearance` **a ordem importa**: ativar o desfoque e só depois desligar a moldura, o que mantém os 8px com a sombra leve.
- No glass, a página não pinta fundo com borda dura: apareceria um contorno durante a animação.
- A ilha usa `overflow-clip`, não `overflow-hidden`: com `hidden`, focar o campo rola o conteúdo e o "Ness" some e desce durante a animação.
- Em `ChatMessageScroller.tsx`, só a última pergunta tem `scrollAnchor`. Com todas, a `@shadcn/react` 0.3.1 rolava ao topo da conversa quando a resposta tomava o lugar do "pensando", em uma conversa salva ou ao voltar das Configurações.
- Downloads usam `connect` (`actions/network.py`), que alterna IPv4 e IPv6. O padrão do Python tenta antes todos os IPv6, 30 s cada: em uma rede sem IPv6, o YouTube travava por minutos.
- Para mostrar a ilha pelo Rust, usar `ShowWindow` com `SW_SHOWNOACTIVATE`; o `show()` do Tauri rouba o foco.
- `check_screen` roda a cada 500 ms na thread principal: corrige posição e tamanho e procura tela cheia. Precisa continuar leve.
- Tela cheia é a primeira janela comum, de frente para trás, que cobre o monitor inteiro. Janela maximizada com barra de título não conta (com a barra de tarefas oculta ela também cobre tudo), nem overlays, a área de trabalho ou janelas pequenas sempre no topo.
- No Windows 10 a ilha deve funcionar sem o desfoque (não testado).

## Arquivos

| Arquivo | Papel |
|---|---|
| `src-tauri/src/island.rs` | Janelas, posição, animação, recorte, desfoque, tela cheia; comandos `set_island_height`, `set_island_appearance` e `is_island_open` |
| `src-tauri/src/lib.rs` | Cria a ilha, registra os comandos, encerra o app com a janela principal |
| `src-tauri/Cargo.toml` | Crate `windows` |
| `island.html`, `vite.config.ts` | Segunda página do build |
| `src/island/main.tsx` | Entrada da página |
| `src/island/Island.tsx` | Componente da ilha e campo de mensagem |
| `src/components/chat/cards.ts` | Monta todos os cartões, em ordem de importância |
| `src/island/panel.ts` | Qual cartão a ilha mostra e quais são novos |
| `src/island/CardView.tsx` | Desenho de um cartão qualquer, e a altura da ilha |
| `src/island/ChatExchange.tsx`, `src/island/MediaView.tsx` | A pergunta e a resposta; a capa, as barrinhas e o nome da mídia |
| `src/island/island.css` | Tamanhos, temas e animação |
| `src-tauri/src/api_process.rs`, `ness-api/src/ness_api/main.py` | Encerramento da API junto com o app |

Ligação com a conversa:

| Arquivo | Papel |
|---|---|
| `src/core/island.ts` | Eventos e schemas da troca de mensagens; usado pelas duas páginas |
| `src/components/chat/IslandBridge.tsx` | Na janela principal: envia o estado e as configurações, e atende os pedidos da ilha |
| `src-tauri/capabilities/island.json` | Permissões da ilha |
| `src/components/chat/ChatSession.tsx` | Dono da conversa: `messages`, `isLoading`, `error`, `sendMessage` |
| `src/core/turns.ts`, `src/components/chat/ActionTrace.tsx` | A resposta em blocos de texto e de ações, o status e o desenho das ações |
| `src/core/chat.ts` | Tipos do chat, `shouldShowThinkingLoader` e resposta às confirmações |
| `src/pages/__root.tsx` | Onde o `ChatSessionProvider` e o `IslandBridge` são montados |
| `src/app/settings.schema.ts` | Seção "Ilha" das configurações |
| `src/core/shell/showCurrentWindow.ts` | Mostra a janela principal; usado pela bandeja e pela ilha |

Mídia:

| Arquivo | Papel |
|---|---|
| `ness-api/src/ness_api/core/media.py`, `routes/media.py` | Acompanha e controla o que está tocando no Windows |
| `src/core/media.ts`, `src/components/chat/useMedia.ts` | Lê os eventos e diz se a mídia é recente |
| `src/core/events.ts` | Lê qualquer lista de eventos da API e reconecta; usado também pelos lembretes |

Downloads:

| Arquivo | Papel |
|---|---|
| `ness-api/src/ness_api/actions/download.py` | Baixa em outra thread e passa o que demora para o segundo plano |
| `ness-api/src/ness_api/core/downloads.py`, `routes/downloads.py` | A lista, os eventos e a limpeza do que ficou pela metade |
| `src/core/downloads.ts`, `src/components/downloads/` | Cópia da lista na janela principal, o desenho e os avisos |

Lembretes:

| Arquivo | Papel |
|---|---|
| `ness-api/src/ness_api/core/reminders.py` | Guarda, salva e avisa na hora |
| `ness-api/src/ness_api/actions/reminders.py` | Ações de criar, listar e cancelar |
| `ness-api/src/ness_api/routes/reminders.py` | Eventos, adiar e dispensar |
| `ness-api/src/ness_api/brain/prompt.py` | Instruções da Ness, com a hora atual |
| `src/core/reminders.ts` | Lê os eventos da API, reconecta e separa vencidos e contagens |
| `src/components/reminders/RemindersProvider.tsx` | Cópia dos lembretes na janela principal |
| `src/components/reminders/DueReminders.tsx` | Vencidos acima do campo de mensagem |
| `src/island/countdown.ts` | Formato da contagem |

Autonomia:

| Arquivo | Papel |
|---|---|
| `ness-api/src/ness_api/actions/permission.py` | Níveis, riscos e quando perguntar |
| `ness-api/src/ness_api/actions/folders.py` | Pastas conhecidas e proibidas; todo caminho passa por `find_path` |
| `ness-api/src/ness_api/actions/files.py`, `documents.py` | Procurar, listar e ler; texto de PDF e Word |
| `ness-api/src/ness_api/actions/scan.py` | Texto de imagens e páginas escaneadas, em outro processo |
| `ness-api/src/ness_api/actions/changes.py` | Criar pasta, mover, renomear, Lixeira e desfazer |
| `ness-api/src/ness_api/actions/trash.py` | A Lixeira do Windows, sem nunca apagar de vez |
| `ness-api/src/ness_api/core/file_changes.py` | O que a Ness mudou, para desfazer |
| `ness-api/src/ness_api/actions/web.py`, `page.py` | Pesquisar na internet e ler páginas |
| `ness-api/src/ness_api/actions/network.py` | Conexões, e o que é da rede da pessoa |
| `ness-api/src/ness_api/actions/apps.py`, `windows.py`, `sound.py` | Programas, janelas, volume e música |
| `ness-api/src/ness_api/actions/screen.py`, `screen_control.py` | Usar outros programas: a lista para o modelo, o risco de cada clique e a interrupção pelo mouse |
| `ness-api/src/ness_api/actions/uia.py`, `keyboard.py`, `com.py` | UI Automation, teclado e mouse do Windows |
| `ness-api/src/ness_api/search/` | Serviços de pesquisa e a escolha entre eles |
| `src/core/links.ts` | Links nas respostas |
| `src/core/markdown.ts`, `src/components/chat/Markdown.tsx` | Texto formatado, e o mesmo sem formatação para a ilha e as notificações |
| `ness-api/src/ness_api/core/orchestrator.py` | Executa as ações, pede a permissão e limita os passos |
| `ness-api/src/ness_api/routes/chat.py` | Recebe o nível e monta o histórico com as ações anteriores |

Central de notificações:

| Arquivo | Papel |
|---|---|
| `src/core/notices.ts` | A central: compara os avisos ativos e decide som e notificação |
| `src/core/runNotice.ts` | Aviso da resposta à última mensagem: pronta, com erro ou só com um download |
| `src/components/Notifications.tsx` | Junta todos os avisos, com as configurações e o foco |
| `src/core/notifications.ts` | Envia a notificação e escuta o clique |
| `src-tauri/src/alert.rs` | Toca o som dos avisos, respeitando o "Não incomodar" |
| `src/core/sounds.ts`, `src/core/settings/ui/SoundControl.tsx` | Sons disponíveis e o campo das configurações |

Conversas salvas:

| Arquivo | Papel |
|---|---|
| `ness-api/src/ness_api/core/conversations.py` | Lista, lê, salva e apaga, um arquivo por conversa |
| `ness-api/src/ness_api/core/storage.py` | Gravação atômica e cópia do arquivo ilegível; usado também pelos lembretes |
| `ness-api/src/ness_api/routes/conversations.py` | Rotas das conversas |
| `src/core/conversations.ts` | Lê, salva e apaga pela API, e marca a resposta interrompida |
| `src/components/chat/ConversationSidebar.tsx` | Barra lateral com a lista |

Atenção: os eventos do Tauri podem chegar fora de ordem. Por isso o estado vai um envio por vez (`createPublisher`).

## Comandos

```bash
npm run tauri dev                                  # app completo; sobe a API em uma porta livre
npx tsc --noEmit
npx vitest run
cd src-tauri && cargo test --lib && cargo fmt --check
cd src-tauri && cargo test --lib -- --ignored     # toca um som de verdade
cd ness-api && .venv/Scripts/python -m pytest -q
```

Com o `tauri dev` aberto, salvar um arquivo Rust reinicia o app.

## Pendências
- **Vídeos do YouTube:** `download_file` só baixa arquivos; uma página é recusada, e a Ness explica. Quem decide é a ação, pela resposta do site, e não o modelo: com a recusa na descrição da ação, ele negava também links diretos de vídeo. Baixar vídeos pediria outra ação e uma ferramenta própria, a decidir com o usuário.
- **API não volta sozinha:** se ela cair com o app aberto, é preciso reabrir a Ness.
- **Instalador:** sem assinatura digital e sem atualização automática.
- **Falta testar:** troca do monitor principal, jogos em tela cheia exclusiva, Windows 10, outro computador e iniciar com o Windows.
