from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ActionCall:
    name: str
    parameters: dict
    id: str = ""


@dataclass
class BrainResponse:
    text: str
    actions: list[ActionCall] = field(default_factory=list)


@dataclass
class TextDelta:
    text: str


@dataclass
class ToolCalls:
    """Ações pedidas pelo modelo; sempre o último evento da resposta."""

    actions: list[ActionCall]
    # Mensagem no formato do provedor. Volta intacta para o histórico: alguns
    # modelos exigem de volta até o raciocínio que veio junto das chamadas.
    message: dict[str, Any]


def action_result(call: ActionCall, content: str, ok: bool) -> dict[str, Any]:
    """Resultado de uma ação no histórico; cada Brain traduz para o provedor."""
    return {"role": "action", "id": call.id, "content": content, "ok": ok}


def past_actions(text: str, actions: list[ActionCall]) -> dict[str, Any]:
    """Ações de uma resposta anterior; cada Brain traduz para o provedor. Vêm antes
    dos `action_result` delas."""
    return {"role": "assistant", "content": text, "actions": actions}


BrainStreamEvent = TextDelta | ToolCalls


class Brain(ABC):
    @abstractmethod
    async def get_response(self, messages: list[dict]) -> BrainResponse: ...

    @abstractmethod
    def stream_response(
        self, messages: list[dict]
    ) -> AsyncIterator[BrainStreamEvent]: ...
