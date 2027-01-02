"""Testes do Orchestrator com Brain falso: sem microfone, sem API, sem GPU."""

import asyncio

import pytest

from ness_api.actions.progress import report_progress
from ness_api.actions.registry import Action, ActionResult
from ness_api.brain.base import ActionCall, TextDelta, ToolCalls
from ness_api.core import (
    ActionFinished,
    ActionProgress,
    ActionStarted,
    Confirmations,
    Failed,
    FrontendAction,
    NeedsConfirmation,
    Orchestrator,
    Say,
)
from ness_api.core.exceptions import InvalidApiKeyError

SCHEMA = {"type": "object", "properties": {}}
USER = {"role": "user", "content": "oi"}


class FakeBrain:
    """Devolve respostas roteirizadas e registra o histórico de cada chamada."""

    def __init__(self, *responses, loop_last: bool = False):
        self._responses = list(responses)
        self._loop_last = loop_last
        self.calls: list[list[dict]] = []

    async def stream_response(self, messages: list[dict]):
        self.calls.append(list(messages))
        if self._loop_last:
            item = self._responses[0]
        elif self._responses:
            item = self._responses.pop(0)
        else:
            raise AssertionError("brain chamado mais vezes que o esperado")
        if isinstance(item, Exception):
            raise item
        for event in item:
            yield event


def call(name: str = "act", id: str = "call-1", **params) -> ActionCall:
    return ActionCall(name=name, parameters=params, id=id)


def reply(text: str = "", *calls: ActionCall) -> list:
    events: list = [TextDelta(text)] if text else []
    if calls:
        message = {"role": "assistant", "content": "original"}
        events.append(ToolCalls(actions=list(calls), message=message))
    return events


def make_action(executor, risk="none") -> Action:
    return Action(
        name="act",
        description="x",
        parameters_schema=SCHEMA,
        executor=executor,
        risk=risk,
    )


async def exec_final(**_):
    return ActionResult(type="final", status=True, content="ok")


async def exec_followup(**_):
    return ActionResult(type="requires_response", status=True, content={"x": 1})


async def exec_boom(**_):
    raise RuntimeError("boom")


async def exec_none(**_):
    return None


async def exec_must_not_run(**_):
    raise AssertionError("a ação não podia ter sido executada")


def run(orch: Orchestrator) -> list:
    async def collect():
        return [event async for event in orch.handle([USER])]

    return asyncio.run(collect())


def run_answering(orch: Orchestrator, approved: bool) -> list:
    """Responde a cada pedido de confirmação assim que ele aparece."""

    async def collect():
        events = []
        async for event in orch.handle([USER]):
            events.append(event)
            if isinstance(event, NeedsConfirmation):
                assert orch.confirmations.answer(event.confirmation_id, approved)
        return events

    return asyncio.run(collect())


def kinds(events) -> list[str]:
    return [type(e).__name__ for e in events]


def test_only_text():
    brain = FakeBrain([TextDelta("o"), TextDelta("lá")])
    events = run(Orchestrator(brain, actions={}))
    assert events == [Say("o"), Say("lá")]
    assert brain.calls == [[USER]]


def test_final_action_does_not_call_brain_again():
    brain = FakeBrain(reply("abrindo", call()))
    orch = Orchestrator(brain, actions={"act": make_action(exec_final)})
    events = run(orch)
    assert kinds(events) == ["Say", "ActionStarted", "ActionFinished"]
    assert len(brain.calls) == 1


def test_result_goes_back_to_brain_after_its_original_message():
    brain = FakeBrain(reply("vou ver", call()), reply("achei: x=1"))
    orch = Orchestrator(brain, actions={"act": make_action(exec_followup)})
    events = run(orch)
    assert kinds(events) == ["Say", "ActionStarted", "ActionFinished", "Say"]
    assert events[-1] == Say("achei: x=1")
    assert brain.calls[1] == [
        USER,
        {"role": "assistant", "content": "original"},
        {"role": "action", "id": "call-1", "content": '{"x": 1}', "ok": True},
    ]


def test_every_call_has_a_result_even_if_only_one_needs_a_reply():
    """Os provedores recusam o histórico se faltar o resultado de uma chamada."""
    brain = FakeBrain(
        reply("", call(id="call-1"), call("other", id="call-2")), reply("pronto")
    )
    actions = {"act": make_action(exec_final), "other": make_action(exec_followup)}
    run(Orchestrator(brain, actions=actions))
    results = [m["id"] for m in brain.calls[1] if m["role"] == "action"]
    assert results == ["call-1", "call-2"]


def test_executor_error_goes_back_to_brain():
    brain = FakeBrain(reply("", call()), reply("deu ruim"))
    orch = Orchestrator(brain, actions={"act": make_action(exec_boom)})
    events = run(orch)
    finished = next(e for e in events if isinstance(e, ActionFinished))
    assert finished.ok is False and finished.error == "boom"
    result = brain.calls[1][-1]
    assert result["ok"] is False and "boom" in result["content"]


def test_none_result_counts_as_success():
    """Regressão: end_conversation devolve None e antes estourava AttributeError."""
    brain = FakeBrain(reply("tchau", call()))
    orch = Orchestrator(brain, actions={"act": make_action(exec_none)})
    events = run(orch)
    finished = next(e for e in events if isinstance(e, ActionFinished))
    assert finished.ok is True
    assert len(brain.calls) == 1


def test_ask_without_anyone_to_answer_is_denied():
    action = make_action(exec_must_not_run, risk="high")
    brain = FakeBrain(reply("", call()), reply("ok, não faço"))
    events = run(Orchestrator(brain, actions={"act": action}))
    assert kinds(events) == ["ActionFinished", "Say"]
    assert events[0].denied is True


def test_ask_runs_only_after_the_approval():
    action = make_action(exec_final, risk="high")
    brain = FakeBrain(reply("", call(app="x")))
    orch = Orchestrator(brain, {"act": action}, Confirmations())
    events = run_answering(orch, approved=True)
    assert kinds(events) == ["NeedsConfirmation", "ActionStarted", "ActionFinished"]
    assert (events[0].name, events[0].parameters) == ("act", {"app": "x"})
    assert events[-1].ok is True


def test_ask_denied_does_not_run_and_tells_the_brain():
    action = make_action(exec_must_not_run, risk="high")
    brain = FakeBrain(reply("", call()), reply("ok, não faço"))
    orch = Orchestrator(brain, {"act": action}, Confirmations())
    events = run_answering(orch, approved=False)
    assert kinds(events) == ["NeedsConfirmation", "ActionFinished", "Say"]
    assert events[1].denied is True
    assert "denied" in brain.calls[1][-1]["content"]


@pytest.mark.parametrize(
    ("risk", "autonomy", "asks"),
    [
        ("none", "ask", False),
        ("low", "ask", True),
        ("low", "balanced", False),
        ("medium", "balanced", True),
        ("medium", "autonomous", False),
        ("high", "autonomous", True),
    ],
)
def test_the_risk_and_the_autonomy_decide_if_it_asks(risk, autonomy, asks):
    action = make_action(exec_final, risk=risk)
    brain = FakeBrain(reply("", call()))
    orch = Orchestrator(brain, {"act": action}, Confirmations(), autonomy=autonomy)
    events = run_answering(orch, approved=True)
    assert kinds(events) == [
        *(["NeedsConfirmation"] if asks else []),
        "ActionStarted",
        "ActionFinished",
    ]
    if asks:
        assert events[0].high_risk is (risk == "high")


@pytest.mark.parametrize(
    ("autonomy", "asked"),
    [
        ("ask", ["word", "word", "chrome", "word", "word"]),
        # Uma vez por programa. O que pode não ter volta sempre pergunta.
        ("balanced", ["word", "chrome", "word"]),
        ("autonomous", ["word"]),
    ],
)
def test_controlling_a_program_asks_once(autonomy, asked):
    action = make_action(exec_final, risk=lambda parameters: parameters["risk"])
    action.program = lambda parameters: parameters["program"]
    calls = [
        call(id=str(number), program=program, risk=risk)
        for number, (program, risk) in enumerate(
            [
                ("word", "medium"),
                ("word", "medium"),
                ("chrome", "medium"),
                ("word", "high"),
                ("word", "medium"),
            ]
        )
    ]
    orch = Orchestrator(
        FakeBrain(reply("", *calls)),
        {"act": action},
        Confirmations(),
        autonomy=autonomy,
    )
    events = run_answering(orch, approved=True)
    requests = [event for event in events if isinstance(event, NeedsConfirmation)]
    assert [event.program for event in requests] == asked
    for event in requests:
        assert event.whole_conversation is (
            autonomy == "balanced" and not event.high_risk
        )
    assert kinds(events).count("ActionFinished") == 5


def test_an_allowed_program_is_remembered_in_the_conversation():
    def ask(programs, autonomy="balanced", risk="medium"):
        action = make_action(exec_final, risk=risk)
        action.program = lambda _parameters: "word"
        orch = Orchestrator(
            FakeBrain(reply("", call())),
            {"act": action},
            Confirmations(),
            autonomy=autonomy,
            programs=programs,
        )
        return "NeedsConfirmation" in kinds(run_answering(orch, approved=True))

    programs = set()
    assert ask(programs) and programs == {"word"}
    assert not ask(programs)
    # Enviar, comprar ou apagar pergunta sempre, e outro nível tem as suas regras.
    assert ask(programs, risk="high") and ask(programs, autonomy="ask")
    assert ask(set())


def test_a_denied_program_asks_again():
    action = make_action(exec_must_not_run, risk="medium")
    action.program = lambda _parameters: "word"
    calls = [call(id="1"), call(id="2")]
    brain = FakeBrain(reply("", *calls), reply("ok, não faço"))
    orch = Orchestrator(brain, {"act": action}, Confirmations(), autonomy="balanced")
    events = run_answering(orch, approved=False)
    assert kinds(events).count("NeedsConfirmation") == 2


def test_an_action_that_already_knows_it_will_fail_does_not_ask():
    def risk(_parameters):
        raise ValueError("There is no item 3 now.")

    brain = FakeBrain(reply("", call()), reply("ok"))
    orch = Orchestrator(
        brain,
        {"act": make_action(exec_must_not_run, risk=risk)},
        Confirmations(),
        autonomy="ask",
    )
    events = run_answering(orch, approved=True)
    assert "NeedsConfirmation" not in kinds(events)
    assert "There is no item 3 now." in str(brain.calls[1][-1])


def test_the_risk_may_depend_on_the_parameters():
    action = make_action(
        exec_final, risk=lambda parameters: "medium" if parameters else "low"
    )
    for parameters, asks in (({}, False), ({"replace": True}, True)):
        brain = FakeBrain(reply("", call(**parameters)))
        orch = Orchestrator(
            brain, {"act": action}, Confirmations(), autonomy="balanced"
        )
        events = run_answering(orch, approved=True)
        assert ("NeedsConfirmation" in kinds(events)) is asks


@pytest.mark.parametrize(
    ("autonomy", "amounts", "asks"),
    [
        ("balanced", [10], 0),
        ("balanced", [11], 1),
        # Um por vez também conta, e a permissão começa outra contagem.
        ("balanced", [1] * 11, 1),
        ("balanced", [6, 6, 6], 1),
        ("balanced", [1] * 22, 2),
        ("autonomous", [200], 0),
    ],
)
def test_changing_many_files_asks(autonomy, amounts, asks):
    action = make_action(exec_final, risk="low")
    action.changes = lambda parameters: parameters["amount"]
    calls = [call(id=str(i), amount=amount) for i, amount in enumerate(amounts)]
    orch = Orchestrator(
        FakeBrain(reply("", *calls)),
        {"act": action},
        Confirmations(),
        autonomy=autonomy,
    )
    events = run_answering(orch, approved=True)
    asked = [event for event in events if isinstance(event, NeedsConfirmation)]
    assert len(asked) == asks
    assert all(event.many_files > 10 for event in asked)


def test_the_number_of_files_is_only_said_when_it_is_the_reason():
    action = make_action(exec_final, risk="low")
    action.changes = lambda _parameters: 11
    orch = Orchestrator(
        FakeBrain(reply("", call())), {"act": action}, Confirmations(), autonomy="ask"
    )
    asked = run_answering(orch, approved=True)[0]
    assert isinstance(asked, NeedsConfirmation) and asked.many_files is None


def test_an_action_that_does_not_say_its_risk_always_asks():
    action = Action(name="act", parameters_schema=SCHEMA, executor=exec_must_not_run)
    brain = FakeBrain(reply("", call()), reply("ok, não faço"))
    orch = Orchestrator(brain, {"act": action}, Confirmations(), autonomy="autonomous")
    events = run_answering(orch, approved=False)
    assert kinds(events)[0] == "NeedsConfirmation"


def leaking_actions() -> dict[str, Action]:
    return {
        "read": Action(
            name="read",
            parameters_schema=SCHEMA,
            executor=exec_followup,
            risk="low",
            reads_private=True,
        ),
        "open": Action(
            name="open",
            parameters_schema=SCHEMA,
            executor=exec_final,
            risk="low",
            address="url",
        ),
    }


def asked_by(url, *, text="oi", autonomy="autonomous", **options):
    """O pedido de permissão para abrir o endereço; sem dizer, no nível mais livre."""
    orch = Orchestrator(
        FakeBrain(reply("", call("open", url=url))),
        leaking_actions(),
        Confirmations(),
        autonomy=autonomy,
        **options,
    )

    async def first():
        async for event in orch.handle([{"role": "user", "content": text}]):
            return event if isinstance(event, NeedsConfirmation) else None

    return asyncio.run(first())


def test_an_address_of_the_local_network_asks_unless_the_user_wrote_it():
    asked = asked_by("http://192.168.0.1/reiniciar")
    assert asked.is_local and not asked.may_leak
    # Nem um link de uma página libera.
    assert asked_by("http://roteador/x", addresses=["http://roteador/x"]).is_local
    assert asked_by("http://192.168.0.1", text="abre 192.168.0.1") is None


def test_the_addresses_of_earlier_results_do_not_ask():
    known = {"has_private": True, "addresses": ["https://a.com/x"]}
    assert asked_by("https://a.com/x", **known) is None
    assert asked_by("https://a.com/x/", **known) is None
    assert asked_by("https://a.com/x?d=segredo", **known).may_leak


def test_a_trusted_site_asks_only_below_the_freest_level():
    private = {"has_private": True, "text": "abre no youtube"}
    search = "https://www.youtube.com/results?search_query=a"
    assert asked_by(search, **private) is None
    assert asked_by(search, autonomy="balanced", **private).may_leak
    assert asked_by("https://mau.com/?d=segredo", **private).may_leak
    found = "https://stremio.com/downloads"
    assert asked_by(found, **private).may_leak
    assert asked_by(found, sites=["stremio.com"], **private) is None
    # Citar não libera a rede da pessoa.
    assert asked_by("https://192.168.0.1/x", sites=["192.168.0.1"], **private).is_local


def test_the_sites_of_a_search_can_be_opened():
    actions = leaking_actions()

    async def search(**_):
        return ActionResult("requires_response", True, "ok", sites=("b.com",))

    actions["search"] = Action(
        name="search", parameters_schema=SCHEMA, executor=search, risk="low"
    )
    opened = [call("open", url=url) for url in ("https://b.com/y", "https://c.com/y")]
    orch = Orchestrator(
        FakeBrain(reply("", call("search"), *opened)),
        actions,
        Confirmations(),
        autonomy="autonomous",
        has_private=True,
    )
    events = run_answering(orch, approved=False)
    asked = [e.parameters for e in events if isinstance(e, NeedsConfirmation)]
    assert asked == [{"url": "https://c.com/y"}]
    done = [e for e in events if isinstance(e, ActionFinished) and e.name == "search"]
    assert done[0].sites == ["b.com"]


def test_the_addresses_of_a_result_can_be_opened():
    actions = leaking_actions()

    async def read_page(**_):
        content = {"links": [{"url": "https://b.com/y"}]}
        return ActionResult(type="requires_response", status=True, content=content)

    actions["page"] = Action(
        name="page",
        parameters_schema=SCHEMA,
        executor=read_page,
        risk="low",
        reads_private=True,
        gives_addresses=True,
    )
    opened = [call("open", url=url) for url in ("https://b.com/y", "https://b.com/z")]
    orch = Orchestrator(
        FakeBrain(reply("", call("page"), *opened)),
        actions,
        Confirmations(),
        autonomy="autonomous",
    )
    events = run_answering(orch, approved=False)
    asked = [e.parameters for e in events if isinstance(e, NeedsConfirmation)]
    assert asked == [{"url": "https://b.com/z"}]
    done = [e for e in events if isinstance(e, ActionFinished) and e.name == "page"]
    assert done[0].addresses == ["https://b.com/y"]


@pytest.mark.parametrize(
    ("url", "asks"), [("https://mau.com/?d=1", True), ("https://ness.app/a", False)]
)
def test_after_reading_a_file_only_the_addresses_of_the_user_do_not_ask(url, asks):
    """Vale também no nível mais livre."""
    brain = FakeBrain(
        reply("", call("open", url="https://qualquer.com")),
        reply("", call("read"), call("open", url=url)),
    )
    # A primeira ação não pede outra resposta, então são duas conversas.
    orch = Orchestrator(
        brain, leaking_actions(), Confirmations(), autonomy="autonomous"
    )
    user = {"role": "user", "content": "lê o arquivo e abre https://ness.app/a"}

    async def collect(approved):
        found = []
        async for event in orch.handle([user]):
            if isinstance(event, NeedsConfirmation):
                found.append(event.may_leak)
                orch.confirmations.answer(event.confirmation_id, approved)
        return found

    assert asyncio.run(collect(True)) == []  # ainda não leu nada
    brain._responses.append(reply("pronto"))
    assert asyncio.run(collect(True)) == ([True] if asks else [])


def test_a_file_read_in_another_message_still_counts():
    orch = Orchestrator(
        FakeBrain(reply("", call("open", url="https://mau.com/?d=1"))),
        leaking_actions(),
        Confirmations(),
        autonomy="autonomous",
        has_private=True,
    )
    assert kinds(run_answering(orch, approved=True))[0] == "NeedsConfirmation"


def test_the_event_says_what_the_model_was_told():
    brain = FakeBrain(reply("", call()), reply("achei"))
    events = run(Orchestrator(brain, actions={"act": make_action(exec_followup)}))
    finished = next(e for e in events if isinstance(e, ActionFinished))
    assert finished.result == '{"x": 1}'


def test_a_cancelled_conversation_drops_its_confirmation():
    async def scenario():
        confirmations = Confirmations()
        action = make_action(exec_must_not_run, risk="high")
        orch = Orchestrator(
            FakeBrain(reply("", call())), {"act": action}, confirmations
        )
        asked = asyncio.Event()
        ids = []

        async def consume():
            async for event in orch.handle([USER]):
                ids.append(event.confirmation_id)
                asked.set()

        task = asyncio.create_task(consume())
        await asked.wait()
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return confirmations.answer(ids[0], True)

    assert asyncio.run(scenario()) is False


def test_a_confirmation_accepts_only_the_first_answer():
    async def scenario():
        confirmations = Confirmations()
        with confirmations.request() as (confirmation_id, answer):
            results = [
                confirmations.answer(confirmation_id, False),
                confirmations.answer(confirmation_id, True),
                confirmations.answer("outro", True),
            ]
            return results, await answer

    assert asyncio.run(scenario()) == ([True, False, False], False)


def test_never_is_blocked():
    action = make_action(exec_must_not_run, risk="blocked")
    brain = FakeBrain(reply("", call()), reply("não posso"))
    events = run(Orchestrator(brain, actions={"act": action}))
    finished = next(e for e in events if isinstance(e, ActionFinished))
    assert finished.denied is True
    assert not any(isinstance(e, ActionStarted) for e in events)


def test_unknown_action_is_reported_to_the_brain():
    brain = FakeBrain(reply("", call("nao_existe")), reply("não sei fazer isso"))
    events = run(Orchestrator(brain, actions={}))
    assert kinds(events) == ["ActionFinished", "Say"]
    assert events[0].ok is False


def test_frontend_action_is_emitted_not_executed():
    action = Action(
        name="act", description="x", parameters_schema=SCHEMA, location="frontend"
    )
    brain = FakeBrain(reply("", call(app="spotify")))
    events = run(Orchestrator(brain, actions={"act": action}))
    assert events == [FrontendAction("call-1", "act", {"app": "spotify"})]


def test_max_steps_stops_infinite_loop():
    brain = FakeBrain(reply("de novo", call()), loop_last=True)
    orch = Orchestrator(brain, actions={"act": make_action(exec_followup)}, max_steps=3)
    events = run(orch)
    assert isinstance(events[-1], Failed)
    assert len(brain.calls) == 3


def test_brain_errors_become_failed():
    known = FakeBrain(InvalidApiKeyError("A chave é inválida."))
    assert run(Orchestrator(known, actions={})) == [
        Failed("A chave é inválida.", "invalid_api_key")
    ]
    # Detalhes de um erro inesperado vão para o log, não para o usuário.
    unknown = run(Orchestrator(FakeBrain(RuntimeError("segredo")), actions={}))
    assert unknown[0].code == "internal_error"
    assert "segredo" not in unknown[0].message


def test_progress_of_an_action_reaches_the_events_once_per_percent():
    def work():
        for step in range(1001):
            report_progress(step / 1000)

    async def executor():
        await asyncio.to_thread(work)

    orch = Orchestrator(FakeBrain(reply("", call())), {"act": make_action(executor)})
    events = run(orch)
    progress = [e.progress for e in events if isinstance(e, ActionProgress)]
    assert [int(value * 100) for value in progress] == list(range(101))
    assert kinds(events)[0] == "ActionStarted"
    assert kinds(events)[-1] == "ActionFinished"


def test_progress_outside_an_action_is_ignored():
    report_progress(0.5)


def test_a_cancelled_conversation_stops_its_action():
    async def scenario():
        state = []
        started = asyncio.Event()

        async def executor():
            started.set()
            try:
                await asyncio.sleep(60)
            finally:
                state.append("stopped")

        orch = Orchestrator(
            FakeBrain(reply("", call())), {"act": make_action(executor)}
        )

        async def consume():
            async for _ in orch.handle([USER]):
                pass

        task = asyncio.create_task(consume())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.sleep(0)
        return state

    assert asyncio.run(scenario()) == ["stopped"]


def typed_action(received: list, risk="none") -> Action:
    async def act(seconds: int, text: str = "padrão"):
        received.append((seconds, text))
        return ActionResult(type="final", status=True, content="ok")

    return Action(executor=act, risk=risk)


def test_parameters_are_converted_to_the_types_of_the_action():
    received: list = []
    brain = FakeBrain(reply("", call(seconds="20")))

    run(Orchestrator(brain, {"act": typed_action(received)}))

    assert received == [(20, "padrão")]


@pytest.mark.parametrize(
    "params, problem",
    [({"seconds": "logo"}, "seconds"), ({}, "seconds"), ({"seconds": 1, "x": 2}, "x")],
)
def test_invalid_parameters_go_back_to_the_model_without_asking(params, problem):
    received: list = []
    brain = FakeBrain(reply("", call(**params)), reply("Corrigido."))
    action = typed_action(received, risk="high")

    events = run(Orchestrator(brain, {"act": action}, Confirmations()))

    assert received == []
    assert not any(isinstance(e, NeedsConfirmation | ActionStarted) for e in events)
    result = brain.calls[1][-1]
    assert result["ok"] is False
    assert result["content"].startswith(f"Invalid parameters: {problem}: ")
