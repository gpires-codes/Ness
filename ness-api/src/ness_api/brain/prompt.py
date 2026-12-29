from datetime import datetime

# O modelo erra o dia da semana ao calculá-lo, e o nome do sistema vem em inglês.
WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")


def system_prompt(now: datetime | None = None) -> str:
    """Instruções da Ness, com a hora do computador no momento da chamada."""
    now = now or datetime.now().astimezone()
    return (
        "Você é a Ness, uma assistente de voz. Seja breve nas respostas.\n\n"
        f"Data e hora locais do usuário: {WEEKDAYS[now.weekday()]}, "
        f"{now.isoformat(timespec='seconds')}"
    )
