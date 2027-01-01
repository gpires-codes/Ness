"""O que está tocando no computador, para a ilha. Só existe no Windows.

Fica no computador: nada daqui vai para o modelo.
"""

import asyncio
import base64
import logging
from collections.abc import AsyncIterator, Callable
from functools import cache
from typing import Any, Literal

from pydantic import BaseModel

from ness_api.actions.apps import installed_apps
from ness_api.actions.sound import sort_players

logger = logging.getLogger(__name__)

Command = Literal["play", "pause", "next", "previous"]

_CHANGING, _PLAYING, _PAUSED = 2, 4, 5
_TEXT_LENGTH = 200
# O menor lado da capa: o dobro do que a ilha mostra, para telas com zoom.
_COVER_SIDE = 128
_MAX_COVER_BYTES = 10_000_000
# Uma troca de música chega em vários avisos seguidos.
_SETTLE_SECONDS = 0.15


class Media(BaseModel):
    # O identificador do programa para o Windows.
    id: str
    program: str
    state: Literal["playing", "paused"]
    title: str
    artist: str
    # Endereço `data:` de um JPEG pequeno.
    cover: str | None
    can_skip: bool
    can_go_back: bool


class NotAccepted(Exception):
    """O programa fechou ou não aceitou o comando."""


async def _manager() -> Any:
    # Só ao usar, para não atrasar a abertura da API.
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
    )

    return await Manager.request_async()


@cache
def _program_names() -> dict[str, str]:
    return {app_id: name for name, app_id in installed_apps().items()}


async def _program_name(app_id: str) -> str:
    try:
        name = (await asyncio.to_thread(_program_names)).get(app_id)
    except OSError:
        name = None
    # Um programa fora do menu Iniciar: "C:\\Jogos\\player.exe" ou "player.exe".
    return name or app_id.rsplit("\\", 1)[-1].rsplit("!", 1)[-1].removesuffix(".exe")


async def _read_cover(thumbnail: Any) -> str | None:
    """A capa original passa de 100 KB, e vai para a ilha a cada mudança nela."""
    if thumbnail is None:
        return None
    from winrt.windows.graphics.imaging import (
        BitmapAlphaMode,
        BitmapDecoder,
        BitmapEncoder,
        BitmapInterpolationMode,
        BitmapPixelFormat,
        BitmapTransform,
        ColorManagementMode,
        ExifOrientationMode,
    )
    from winrt.windows.storage.streams import DataReader, InMemoryRandomAccessStream

    try:
        source = await thumbnail.open_read_async()
        if source.size > _MAX_COVER_BYTES:
            return None
        decoder = await BitmapDecoder.create_async(source)
        width, height = decoder.pixel_width, decoder.pixel_height
        scale = min(1, _COVER_SIDE / min(width, height))
        transform = BitmapTransform()
        transform.scaled_width = max(1, round(width * scale))
        transform.scaled_height = max(1, round(height * scale))
        transform.interpolation_mode = BitmapInterpolationMode.FANT
        bitmap = await decoder.get_software_bitmap_transformed_async(
            BitmapPixelFormat.BGRA8,
            BitmapAlphaMode.IGNORE,
            transform,
            ExifOrientationMode.RESPECT_EXIF_ORIENTATION,
            ColorManagementMode.DO_NOT_COLOR_MANAGE,
        )
        target = InMemoryRandomAccessStream()
        encoder = await BitmapEncoder.create_async(
            BitmapEncoder.jpeg_encoder_id, target
        )
        encoder.set_software_bitmap(bitmap)
        await encoder.flush_async()
        reader = DataReader(target.get_input_stream_at(0))
        await reader.load_async(target.size)
        data = bytearray(target.size)
        reader.read_bytes(data)
    except (OSError, ZeroDivisionError):
        return None  # a música segue sem capa
    return f"data:image/jpeg;base64,{base64.b64encode(data).decode()}"


async def _read(manager: Any, last: Media | None) -> Media | None:
    """O que a pessoa ouve ou, sem nada tocando, o que ela pausou por último."""
    for player in sort_players(manager):
        info = player.get_playback_info()
        status = int(info.playback_status)
        if status not in (_CHANGING, _PLAYING, _PAUSED):
            continue
        app_id = player.source_app_user_model_id
        is_paused = status == _PAUSED
        if status == _CHANGING and last is not None and last.id == app_id:
            # Entre uma música e outra, ele ainda não diz se vai tocar.
            is_paused = last.state == "paused"
        try:
            media = await player.try_get_media_properties_async()
        except OSError:
            continue  # ainda não disse o que toca; outro aviso vem depois
        return Media(
            id=app_id,
            program=await _program_name(app_id),
            state="paused" if is_paused else "playing",
            title=(media.title or "")[:_TEXT_LENGTH],
            artist=(media.artist or "")[:_TEXT_LENGTH],
            cover=await _read_cover(media.thumbnail),
            can_skip=bool(info.controls.is_next_enabled),
            can_go_back=bool(info.controls.is_previous_enabled),
        )
    return None


class _Listeners:
    """Os avisos do Windows chegam em outra thread, e precisam ser desligados."""

    def __init__(self, notify: Callable[[], None]) -> None:
        self._notify = notify
        self._stop: list[Callable[[], None]] = []

    def listen(self, source: Any, *events: str) -> None:
        for event in events:
            token = getattr(source, f"add_{event}")(lambda *_: self._notify())
            remove = getattr(source, f"remove_{event}")
            self._stop.append(lambda remove=remove, token=token: remove(token))

    def close(self) -> None:
        for stop in self._stop:
            try:
                stop()
            except OSError:
                pass  # o programa já fechou
        self._stop.clear()


async def watch_media() -> AsyncIterator[Media | None]:
    """O que está tocando agora e a cada mudança."""
    loop = asyncio.get_running_loop()
    changed = asyncio.Event()

    def notify() -> None:
        try:
            loop.call_soon_threadsafe(changed.set)
        except RuntimeError:
            pass  # a API está fechando

    try:
        manager = await _manager()
    except (ImportError, OSError):
        logger.warning("Windows does not say what is playing", exc_info=True)
        yield None
        await asyncio.Event().wait()
        return

    general, players = _Listeners(notify), _Listeners(notify)
    try:
        general.listen(manager, "sessions_changed", "current_session_changed")
        last: Media | None = None
        is_first = True
        while True:
            changed.clear()
            # De novo a cada vez: um programa pode ter aberto. Antes de ler, para
            # nenhuma mudança escapar.
            players.close()
            for player in manager.get_sessions():
                players.listen(
                    player, "media_properties_changed", "playback_info_changed"
                )
            current = await _read(manager, last)
            if is_first or current != last:
                yield current
            is_first, last = False, current
            await changed.wait()
            await asyncio.sleep(_SETTLE_SECONDS)
    finally:
        general.close()
        players.close()


async def control_media(app_id: str, command: Command) -> None:
    """Só o programa que a ilha mostra: outro pode ter começado a tocar."""
    manager = await _manager()
    for player in manager.get_sessions():
        if player.source_app_user_model_id != app_id:
            continue
        match command:
            case "play":
                accepted = await player.try_play_async()
            case "pause":
                accepted = await player.try_pause_async()
            case "next":
                accepted = await player.try_skip_next_async()
            case "previous":
                accepted = await player.try_skip_previous_async()
        if accepted:
            return
    raise NotAccepted
