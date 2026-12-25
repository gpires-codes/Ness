import inspect
from collections.abc import Callable
from typing import Any, get_type_hints

from pydantic import BaseModel, ConfigDict, ValidationError, create_model


def build_parameters_model(fn: Callable) -> type[BaseModel]:
    """Generates a model from a function's signature and type hints."""
    sig = inspect.signature(fn)
    hints = get_type_hints(fn, include_extras=True)

    fields = {}
    for param_name, param in sig.parameters.items():
        annotation = hints.get(param_name, str)
        default = ... if param.default is inspect.Parameter.empty else param.default
        fields[param_name] = (annotation, default)

    return create_model(
        f"{fn.__name__}Params", __config__=ConfigDict(extra="forbid"), **fields
    )


def parse_parameters(
    model: type[BaseModel], parameters: dict[str, Any]
) -> dict[str, Any]:
    """Converte o que der ("20" vira 20) e recusa o resto.

    O erro é um ValueError escrito para o modelo corrigir a chamada.
    """
    try:
        parsed = model.model_validate(parameters)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}"
            for problem in error.errors()
        )
        raise ValueError(f"Invalid parameters: {problems}") from error
    # Só o que foi enviado: o resto fica com o valor padrão da função.
    return {name: getattr(parsed, name) for name in parsed.model_fields_set}
