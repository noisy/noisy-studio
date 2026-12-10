"""The Mac's current default output device, read from CoreAudio each time.

PortAudio learns the default output once, when it initializes, and the
daemon re-initializes it only when the microphone reopens. A real-time
session's stream therefore stayed on the device that was the default when
the engine started (a headset, say) after the Mac switched - for example to
"Microsoft Teams Audio" while a screen is shared with sound - although every
ordinary reply (a new afplay/mpv per reply) followed the switch. Reading the
default from CoreAudio and finding it in PortAudio's device list lets the
real-time stream follow it too. A device that appeared after PortAudio last
initialized is not in that list; the stream then stays where it is.
"""

from __future__ import annotations

import ctypes
import functools
import sys
from collections.abc import Iterable, Mapping
from typing import Any

import sounddevice as sd

_CORE_AUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
_CORE_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"


def _fourcc(code: str) -> int:
    return int.from_bytes(code.encode("ascii"), "big")


_SYSTEM_OBJECT = 1  # kAudioObjectSystemObject
_DEFAULT_OUTPUT = _fourcc("dOut")  # kAudioHardwarePropertyDefaultOutputDevice
_NAME = _fourcc("lnam")  # kAudioObjectPropertyName: the name PortAudio lists too
_SCOPE_GLOBAL = _fourcc("glob")  # kAudioObjectPropertyScopeGlobal
_ELEMENT_MAIN = 0  # kAudioObjectPropertyElementMain
_UTF8 = 0x08000100  # kCFStringEncodingUTF8
_NAME_BUFFER_BYTES = 512


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


@functools.cache
def _frameworks() -> tuple[ctypes.CDLL, ctypes.CDLL]:
    core_audio = ctypes.CDLL(_CORE_AUDIO)
    core_foundation = ctypes.CDLL(_CORE_FOUNDATION)
    core_audio.AudioObjectGetPropertyData.argtypes = [
        ctypes.c_uint32, ctypes.POINTER(_Address), ctypes.c_uint32, ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
    core_audio.AudioObjectGetPropertyData.restype = ctypes.c_int32
    core_foundation.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    core_foundation.CFStringGetCString.restype = ctypes.c_bool
    core_foundation.CFRelease.argtypes = [ctypes.c_void_p]
    core_foundation.CFRelease.restype = None
    return core_audio, core_foundation


def _read_property(core_audio: ctypes.CDLL, audio_object: int, selector: int, out: Any) -> bool:
    address = _Address(selector, _SCOPE_GLOBAL, _ELEMENT_MAIN)
    size = ctypes.c_uint32(ctypes.sizeof(out))
    status = core_audio.AudioObjectGetPropertyData(audio_object, ctypes.byref(address), 0, None,
                                                   ctypes.byref(size), ctypes.byref(out))
    return status == 0


def current_default_output_name() -> str | None:
    """The default output's name as CoreAudio has it now; None off macOS or if it cannot tell."""
    if sys.platform != "darwin":
        return None
    try:
        core_audio, core_foundation = _frameworks()
        device = ctypes.c_uint32(0)
        if not _read_property(core_audio, _SYSTEM_OBJECT, _DEFAULT_OUTPUT, device) or not device.value:
            return None
        name = ctypes.c_void_p()
        if not _read_property(core_audio, device.value, _NAME, name) or not name.value:
            return None
        try:
            buffer = ctypes.create_string_buffer(_NAME_BUFFER_BYTES)
            if not core_foundation.CFStringGetCString(name, buffer, len(buffer), _UTF8):
                return None
            return buffer.value.decode("utf-8")
        finally:
            core_foundation.CFRelease(name)
    except (OSError, AttributeError, UnicodeDecodeError):
        return None


def output_device_index(name: str, devices: Iterable[Mapping[str, Any]]) -> int | None:
    """PortAudio's index of the output device with this name, if it lists one."""
    for position, device in enumerate(devices):
        if device["name"] == name and device["max_output_channels"] > 0:
            return int(device.get("index", position))
    return None


def default_output_index() -> int | None:
    """The PortAudio device to play on now; None keeps PortAudio's own default."""
    name = current_default_output_name()
    return output_device_index(name, sd.query_devices()) if name else None
