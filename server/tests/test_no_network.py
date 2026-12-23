"""Fixture `no_network` chặn mạng nhưng vẫn cho asyncio tạo event loop (Windows dùng socketpair qua 127.0.0.1)."""

from __future__ import annotations

import asyncio
import socket

import pytest


def test_event_loop_and_socketpair_work() -> None:
    assert asyncio.run(asyncio.sleep(0, result=1)) == 1
    a, b = socket.socketpair()
    with a, b:
        a.sendall(b"x")
        assert b.recv(1) == b"x"


@pytest.mark.parametrize("address", [("127.0.0.1", 9), ("203.0.113.1", 443)])
def test_connect_is_still_denied(address: tuple[str, int]) -> None:
    with socket.socket() as s:
        with pytest.raises(AssertionError, match="mạng thật"):
            s.connect(address)
        with pytest.raises(AssertionError, match="mạng thật"):
            s.connect_ex(address)


def test_cache_text_is_written_with_lf(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from vietsub.cache import atomic_write_text

    atomic_write_text(tmp_path / "a.srt", "1\n00:00:00,000 --> 00:00:01,000\nChào\n")
    assert b"\r" not in (tmp_path / "a.srt").read_bytes()
