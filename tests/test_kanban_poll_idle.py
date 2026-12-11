"""poll_event_store only fingerprints the card store while someone listens."""

import asyncio

import skdashboard.dashboard_kanban as dk


class FakeBus:
    def __init__(self) -> None:
        self.subscriber_count = 0
        self.published: list[dict] = []

    def publish(self, message, **_kw):
        self.published.append(message)


def _run(bus, fingerprints, monkeypatch, steps):
    calls = []

    def fake_fp(home):
        calls.append(home)
        return fingerprints[min(len(calls) - 1, len(fingerprints) - 1)]

    monkeypatch.setattr(dk, "_cards_fingerprint", fake_fp)
    monkeypatch.setattr(dk, "BUS", bus)

    async def go():
        task = asyncio.create_task(dk.poll_event_store("h", interval=0.01))
        for step in steps:
            step()
            await asyncio.sleep(0.05)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(go())
    return calls


def test_no_subscribers_no_scan(monkeypatch):
    bus = FakeBus()
    calls = _run(bus, [1], monkeypatch, [lambda: None, lambda: None])
    assert calls == []
    assert bus.published == []


def test_change_while_subscribed_publishes(monkeypatch):
    bus = FakeBus()

    def sub():
        bus.subscriber_count = 1

    calls = _run(bus, [1, 1, 2, 2], monkeypatch, [sub, lambda: None])
    assert calls
    assert bus.published == [{"type": "board_changed"}]


def test_first_poll_after_quiet_spell_is_only_a_baseline(monkeypatch):
    bus = FakeBus()

    def sub():
        bus.subscriber_count = 1

    _run(bus, [5], monkeypatch, [sub])
    assert bus.published == []
