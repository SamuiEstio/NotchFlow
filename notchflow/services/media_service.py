"""Windows Global System Media Transport Controls (GSMTC) media service."""

from __future__ import annotations

import asyncio
import ctypes
import threading
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal

try:
    import winrt.windows.media.control as mc
    import winrt.windows.storage.streams as ss

    HAS_WINRT_MEDIA = True
except Exception:
    HAS_WINRT_MEDIA = False

VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002


def _send_media_vk(vk: int) -> None:
    try:
        user32 = ctypes.windll.user32
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
    except Exception:
        pass


def _td_to_sec(val: object) -> float:
    if val is None:
        return 0.0
    if hasattr(val, "total_seconds"):
        return max(0.0, float(val.total_seconds()))
    if hasattr(val, "duration"):
        return max(0.0, float(val.duration) / 10_000_000.0)
    return 0.0


@dataclass
class MediaInfo:
    available: bool = False
    title: str = ""
    artist: str = ""
    album: str = ""
    app_name: str = ""
    is_playing: bool = False
    can_next: bool = False
    can_prev: bool = False
    duration_sec: float = 0.0
    position_sec: float = 0.0
    thumbnail_bytes: bytes = b""


class MediaService(QObject):
    media_updated = Signal(object)  # MediaInfo

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._info = MediaInfo()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._manager: object | None = None
        self._running = True
        self._last_thumb_key: str = ""
        self._cached_thumb: bytes = b""

        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    @property
    def info(self) -> MediaInfo:
        return self._info

    def stop(self) -> None:
        self._running = False
        if self._loop and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)

    def play_pause(self) -> None:
        self._dispatch_coro(self._cmd_play_pause(), fallback_vk=VK_MEDIA_PLAY_PAUSE)

    def next_track(self) -> None:
        self._dispatch_coro(self._cmd_next(), fallback_vk=VK_MEDIA_NEXT_TRACK)

    def prev_track(self) -> None:
        self._dispatch_coro(self._cmd_prev(), fallback_vk=VK_MEDIA_PREV_TRACK)

    def seek(self, seconds: float) -> None:
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._cmd_seek(seconds), self._loop)

    def _dispatch_coro(self, coro: object, fallback_vk: int) -> None:
        if self._loop and self._loop.is_running() and self._manager is not None:
            asyncio.run_coroutine_threadsafe(coro, self._loop)
        else:
            _send_media_vk(fallback_vk)

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._poll_loop())
        except Exception:
            pass

    async def _poll_loop(self) -> None:
        if not HAS_WINRT_MEDIA:
            return

        while self._running:
            try:
                if self._manager is None:
                    self._manager = (
                        await mc.GlobalSystemMediaTransportControlsSessionManager.request_async()
                    )
                info = await self._read_current_session()
                self._info = info
                self.media_updated.emit(info)
            except Exception:
                # Gracefully stay idle if media broker is unavailable or no session
                if self._info.available:
                    self._info = MediaInfo()
                    self.media_updated.emit(self._info)
                await asyncio.sleep(2.5)
                continue

            await asyncio.sleep(1.0)

    async def _read_current_session(self) -> MediaInfo:
        if self._manager is None:
            return MediaInfo()

        session = self._manager.get_current_session()
        if session is None:
            return MediaInfo()

        props = await session.try_get_media_properties_async()
        playback = session.get_playback_info()
        timeline = session.get_timeline_properties()

        title = (props.title or "").strip() if props else ""
        artist = (props.artist or "").strip() if props else ""
        album = (props.album_title or "").strip() if props else ""

        app_id = ""
        try:
            app_id = session.source_app_user_model_id or ""
        except Exception:
            pass
        app_name = app_id.split("!")[0].split(".")[-1] if app_id else "Media"

        is_playing = False
        can_next = True
        can_prev = True
        if playback is not None:
            is_playing = (
                playback.playback_status
                == mc.GlobalSystemMediaTransportControlsSessionPlaybackStatus.PLAYING
            )
            if playback.controls is not None:
                can_next = bool(playback.controls.is_next_enabled)
                can_prev = bool(playback.controls.is_previous_enabled)

        duration_sec = 0.0
        position_sec = 0.0
        if timeline is not None:
            start_s = _td_to_sec(timeline.start_time)
            end_s = _td_to_sec(timeline.end_time)
            pos_s = _td_to_sec(timeline.position)
            duration_sec = max(0.0, end_s - start_s)
            position_sec = max(0.0, pos_s - start_s)
            if is_playing and timeline.last_updated_time is not None:
                try:
                    # Interpolate elapsed since last update
                    last_ts = timeline.last_updated_time.timestamp()
                    delta = max(0.0, time.time() - last_ts)
                    if delta < 30.0:
                        position_sec = min(duration_sec or (position_sec + delta), position_sec + delta)
                except Exception:
                    pass

        thumb_key = f"{title}|{artist}|{album}"
        if thumb_key != self._last_thumb_key:
            self._last_thumb_key = thumb_key
            self._cached_thumb = await self._read_thumbnail(props)

        return MediaInfo(
            available=bool(title or artist),
            title=title or "Unknown Track",
            artist=artist or app_name,
            album=album,
            app_name=app_name,
            is_playing=is_playing,
            can_next=can_next,
            can_prev=can_prev,
            duration_sec=duration_sec,
            position_sec=position_sec,
            thumbnail_bytes=self._cached_thumb,
        )

    async def _read_thumbnail(self, props: object | None) -> bytes:
        if props is None or getattr(props, "thumbnail", None) is None:
            return b""
        try:
            stream = await props.thumbnail.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > 4_000_000:
                return b""
            reader = ss.DataReader(stream.get_input_stream_at(0))
            await reader.load_async(size)
            buf = bytearray(size)
            reader.read_bytes(buf)
            reader.close()
            stream.close()
            return bytes(buf)
        except Exception:
            return b""

    async def _cmd_play_pause(self) -> None:
        try:
            session = self._manager.get_current_session() if self._manager else None
            if session:
                await session.try_toggle_play_pause_async()
                info = await self._read_current_session()
                self._info = info
                self.media_updated.emit(info)
                return
        except Exception:
            pass
        _send_media_vk(VK_MEDIA_PLAY_PAUSE)

    async def _cmd_next(self) -> None:
        try:
            session = self._manager.get_current_session() if self._manager else None
            if session:
                await session.try_skip_next_async()
                await asyncio.sleep(0.15)
                info = await self._read_current_session()
                self._info = info
                self.media_updated.emit(info)
                return
        except Exception:
            pass
        _send_media_vk(VK_MEDIA_NEXT_TRACK)

    async def _cmd_prev(self) -> None:
        try:
            session = self._manager.get_current_session() if self._manager else None
            if session:
                await session.try_skip_previous_async()
                await asyncio.sleep(0.15)
                info = await self._read_current_session()
                self._info = info
                self.media_updated.emit(info)
                return
        except Exception:
            pass
        _send_media_vk(VK_MEDIA_PREV_TRACK)

    async def _cmd_seek(self, seconds: float) -> None:
        try:
            session = self._manager.get_current_session() if self._manager else None
            if session:
                ticks = max(0, int(seconds * 10_000_000))
                await session.try_change_playback_position_async(ticks)
        except Exception:
            pass
