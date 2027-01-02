"""Eventos emitidos pelo Orchestrator. Voz, UI e scheduler só consomem isto."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Say:
    """Pedaço do texto que o assistente está dizendo (voz fala, UI mostra)."""

    text: str


@dataclass
class NeedsConfirmation:
    """A ação espera por `Confirmations.answer` com este id."""

    confirmation_id: str
    name: str
    parameters: dict[str, Any]
    # A conversa tem conteúdo de um arquivo, e o endereço não veio da pessoa.
    may_leak: bool = False
    # Da rede da pessoa, e não da internet, sem ela ter escrito.
    is_local: bool = False
    # Em quantos arquivos a resposta mexeria, se for este o motivo de perguntar.
    many_files: int | None = None
    # Pergunta em qualquer nível, como abrir um arquivo que pode ser um programa.
    high_risk: bool = False
    # O programa que a ação controla, e se a permissão vale para ele até o fim da
    # conversa.
    program: str | None = None
    whole_conversation: bool = False


@dataclass
class ActionStarted:
    call_id: str
    name: str
    parameters: dict[str, Any]


@dataclass
class ActionProgress:
    """Só para ações que sabem medir; as outras vão do início direto ao fim."""

    call_id: str
    name: str
    parameters: dict[str, Any]
    progress: float  # de 0 a 1


@dataclass
class ActionFinished:
    call_id: str
    name: str
    parameters: dict[str, Any]
    ok: bool
    denied: bool = False
    error: str | None = None
    # O que o modelo ficou sabendo. A conversa guarda para as próximas mensagens.
    result: str = ""
    # Os que vieram no resultado, e que as próximas mensagens podem acessar.
    addresses: list[str] = field(default_factory=list)
    # Os que uma pesquisa achou.
    sites: list[str] = field(default_factory=list)
    # Começou, e continua em segundo plano.
    continues: bool = False


@dataclass
class FrontendAction:
    """Ação com location='frontend': o core não executa, só avisa quem está ouvindo."""

    call_id: str
    name: str
    parameters: dict[str, Any]


@dataclass
class Failed:
    message: str
    code: str


CoreEvent = (
    Say
    | NeedsConfirmation
    | ActionStarted
    | ActionProgress
    | ActionFinished
    | FrontendAction
    | Failed
)
