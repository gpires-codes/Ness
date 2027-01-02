import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Literal

from .permission import Risk
from .schema import build_parameters_model, parse_parameters

JSONValue = str | int | float | bool | None | list["JSONValue"] | dict[str, "JSONValue"]


@dataclass
class ActionResult:
    type: Literal["final", "requires_response"]
    status: bool
    content: JSONValue
    # O trabalho segue depois da resposta, como um download grande.
    continues: bool = False
    # Os que uma pesquisa achou; ver `is_trusted_site`.
    sites: tuple[str, ...] = ()


class Action:
    def __init__(
        self,
        parameters_schema: dict | None = None,
        executor: Callable[..., Awaitable[ActionResult]] | None = None,
        location: Literal["backend", "frontend"] = "backend",
        name: str | None = None,
        description: str | None = None,
        risk: Risk | Callable[[dict[str, Any]], Risk] = "high",
        address: str | None = None,
        reads_private: bool = False,
        changes: Callable[[dict[str, Any]], int] | None = None,
        gives_addresses: bool = False,
        program: Callable[[dict[str, Any]], str] | None = None,
    ):
        """O risco e o nível de autonomia decidem se a Ness pede permissão. O padrão
        é o maior: uma ação que esqueça de dizer o seu sempre pergunta.

        `address` é o parâmetro com o endereço que a ação acessa, e `reads_private`
        diz que o resultado traz conteúdo da pessoa, ou de um site, que pode dar
        ordens. Juntos, eles evitam que um endereço leve a conversa embora.
        `gives_addresses` diz que os endereços do resultado podem ser acessados: eles
        vieram prontos, e não do modelo.

        O risco pode depender dos parâmetros: substituir um arquivo é mais grave que
        mover. `changes` diz em quantos arquivos a ação mexe, para a Ness perguntar
        antes de mexer em muitos.

        `program` diz qual programa a ação controla. No Equilibrado, uma permissão
        vale para ele até o fim da conversa: ninguém aprovaria cada clique.
        """
        if location == "backend" and executor is None:
            raise ValueError("location='backend' requires an executor")

        self.name = name or (executor.__name__ if executor else None)
        self.description = description or (
            inspect.getdoc(executor) if executor else None
        )
        # Com um schema escrito à mão, quem confere os parâmetros é a própria ação.
        self._parameters_model = (
            build_parameters_model(executor)
            if executor and not parameters_schema
            else None
        )
        if self._parameters_model:
            parameters_schema = self._parameters_model.model_json_schema()
        self.parameters_schema = parameters_schema or {
            "type": "object",
            "properties": {},
        }

        if not self.name:
            raise ValueError(
                "Action requires a 'name' (explicit, or derived from executor)"
            )

        self.executor = executor
        self.location = location
        self.risk = risk
        self.address = address
        self.reads_private = reads_private
        self.changes = changes
        self.gives_addresses = gives_addresses
        self.program = program

    def risk_of(self, parameters: dict[str, Any]) -> Risk:
        """Com os parâmetros já conferidos por `parse`. ValueError se a ação já souber
        que não vai funcionar."""
        return self.risk(parameters) if callable(self.risk) else self.risk

    def parse(self, parameters: dict[str, Any]) -> dict[str, Any]:
        """Parâmetros com os tipos do executor; ValueError se não servirem."""
        if self._parameters_model is None:
            return parameters
        return parse_parameters(self._parameters_model, parameters)


ACTIONS: dict[str, Action] = {}


def action_register(action: Action):
    if action.name:
        ACTIONS[action.name] = action
    else:
        return


def list_for_openai() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": a.name,
                "description": a.description,
                "parameters": a.parameters_schema,
            },
        }
        for a in ACTIONS.values()
    ]


def list_for_anthropic() -> list[dict]:
    return [
        {
            "name": a.name,
            "description": a.description,
            "input_schema": a.parameters_schema,
        }
        for a in ACTIONS.values()
    ]
