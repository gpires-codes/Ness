"""O volume do computador e o que está tocando nele. Só existe no Windows."""

import asyncio
import threading
from ctypes import POINTER, byref, c_float, c_int, c_ulong, c_void_p
from typing import Annotated, Any, Literal

from pydantic import Field

from .com import apartment, create_object, guid, method, release
from .files import in_thread
from .folders import NotDone, simplify
from .registry import ActionResult

_ENUMERATOR = guid("bcde0395-e52f-467c-8e3d-c4579291692e")
_I_ENUMERATOR = guid("a95664d2-9614-4f35-a746-de8db63617e6")
_I_VOLUME = guid("5cdf2c82-841e-4546-9722-0cf74078229a")

_default_output = method(4, "GetDefaultAudioEndpoint", c_int, c_int, POINTER(c_void_p))
_activate = method(3, "Activate", c_void_p, c_ulong, c_void_p, POINTER(c_void_p))
_set_level = method(7, "SetMasterVolumeLevelScalar", c_float, c_void_p)
_get_level = method(9, "GetMasterVolumeLevelScalar", POINTER(c_float))
_set_mute = method(14, "SetMute", c_int, c_void_p)
_get_mute = method(15, "GetMute", POINTER(c_int))

_PLAYING = 4
_STATES = {_PLAYING: "playing", 5: "paused"}
_TEXT_LENGTH = 200


def _change_volume(
    level: int | None, change: int | None, muted: bool | None, _: threading.Event
) -> Any:
    with apartment():
        devices, output, volume = c_void_p(), c_void_p(), c_void_p()
        try:
            create_object(_ENUMERATOR, None, 1, _I_ENUMERATOR, byref(devices))
            try:
                _default_output(devices, 0, 1, byref(output))
            except OSError as error:
                raise NotDone("This computer has no sound output now.") from error
            _activate(output, _I_VOLUME, 1, None, byref(volume))

            current, is_muted = c_float(), c_int()
            _get_level(volume, byref(current))
            if level is None and change is not None:
                level = round(current.value * 100) + change
            if level is not None:
                level = min(max(level, 0), 100)
                _set_level(volume, level / 100, None)
                # Quem pede para aumentar quer ouvir.
                if muted is None and level > 0 and (change is None or change > 0):
                    muted = False
            if muted is not None:
                _set_mute(volume, muted, None)
            _get_level(volume, byref(current))
            _get_mute(volume, byref(is_muted))
        finally:
            release(volume, output, devices)
    return {"level": round(current.value * 100), "muted": bool(is_muted.value)}


async def change_volume(
    level: Annotated[
        int | None, Field(ge=0, le=100, description="Volume final, de 0 a 100")
    ] = None,
    change: Annotated[
        int | None,
        Field(
            ge=-100,
            le=100,
            description="Quanto somar ao volume atual, ou tirar, se for negativo. "
            "Para um pedido sem número, use 10 ou -10",
        ),
    ] = None,
    muted: Annotated[
        bool | None, Field(description="true deixa mudo, false devolve o som")
    ] = None,
) -> ActionResult:
    """Muda o volume do computador e diz como ele ficou. Sem nenhum parâmetro, só diz
    como está."""
    return await in_thread(_change_volume, level, change, muted)


def _state(session: Any) -> int:
    return int(session.get_playback_info().playback_status)


async def _describe(session: Any) -> dict[str, str]:
    description = {
        "program": session.source_app_user_model_id,
        "state": _STATES.get(_state(session), "stopped"),
    }
    try:
        media = await session.try_get_media_properties_async()
    except OSError:
        return description  # o programa ainda não disse o que toca
    for name, text in (("title", media.title), ("artist", media.artist)):
        if text:
            description[name] = text[:_TEXT_LENGTH]
    return description


def sort_players(manager: Any) -> list[Any]:
    """O que o usuário ouve vem antes; depois, o que ele usou por último."""
    current = manager.get_current_session()
    last = current.source_app_user_model_id if current else None
    return sorted(
        manager.get_sessions(),
        key=lambda s: (_state(s) != _PLAYING, s.source_app_user_model_id != last),
    )


async def _find_players() -> list[Any]:
    # Só ao usar, para não atrasar a abertura da API.
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
    )

    return sort_players(await Manager.request_async())


async def _control(command: str, program: str) -> dict[str, str]:
    players = await _find_players()
    if not players:
        raise NotDone(
            "Nothing is playing or paused. Open something that plays first, such as "
            "a music program or a video."
        )
    wanted = simplify(program).replace(" ", "")
    player = next(
        (p for p in players if wanted in simplify(p.source_app_user_model_id)), None
    )
    if player is None:
        others = [await _describe(player) for player in players]
        raise NotDone(f"This program is not playing. These are: {others}")

    before = await _describe(player)
    is_playing = before["state"] == "playing"
    match command:
        case "play" if not is_playing:
            accepted = await player.try_play_async()
        case "pause" if is_playing:
            accepted = await player.try_pause_async()
        case "next":
            accepted = await player.try_skip_next_async()
        case "previous":
            accepted = await player.try_skip_previous_async()
        case _:
            return before
    if not accepted:
        raise NotDone(f"The program did not accept it. Now: {before}")
    # O programa leva um instante para contar o que mudou.
    after = before
    for _ in range(15):
        await asyncio.sleep(0.1)
        after = await _describe(player)
        if after != before:
            break
    return after


async def control_music(
    command: Annotated[
        Literal["play", "pause", "next", "previous", "status"],
        Field(description="play continua o que está pausado; status só diz o que toca"),
    ],
    program: Annotated[
        str,
        Field(description="Só se o usuário disser qual. Exemplo: Spotify, Chrome"),
    ] = "",
) -> ActionResult:
    """Controla a música ou o vídeo que já está aberto, como as teclas de mídia do
    teclado, e diz o que está tocando. Não escolhe uma música nova."""
    try:
        content = await _control(command, program)
    except NotDone as problem:
        return ActionResult(
            type="requires_response", status=False, content=str(problem)
        )
    return ActionResult(type="requires_response", status=True, content=content)
