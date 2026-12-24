"""Recent events for the optional OBS alerts source."""
from __future__ import annotations

import secrets
import time
from datetime import datetime, timezone
from typing import Any

from ..timeline import events, parse_date
from .settings import ALERT_KINDS

RECENT_SECONDS = 20
MAX_EVENTS = 8
TEST_SECONDS = 5


def recent_events(progress: Any, now: datetime | None = None) -> list[dict[str, Any]]:
    """Only what just happened, so opening OBS never replays an old event."""
    now = now or datetime.now(timezone.utc)
    found = []
    for event in events(progress, MAX_EVENTS):
        date = parse_date(event['at'])
        if date is not None and -5 <= (now - date).total_seconds() <= RECENT_SECONDS:
            found.append(event)
    return found


class AlertsMixin:
    _alert_test: tuple[float, dict[str, Any]] | None

    def test_alert(self, kind: Any) -> dict[str, bool]:
        """Show an example in every open alerts source; nothing is saved."""
        if kind not in ALERT_KINDS:
            raise ValueError('Aviso desconocido')
        self._alert_test = (time.monotonic(), {'id': 'prueba-' + secrets.token_hex(6), 'kind': kind, 'test': True})
        return {'ok': True}

    def _test_alerts(self) -> list[dict[str, Any]]:
        test = self._alert_test
        return [dict(test[1])] if test and time.monotonic() - test[0] < TEST_SECONDS else []

    def _grave_rev(self, key: str) -> str:
        raise NotImplementedError

    def _alerts_public(self, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Never the internal key, which contains the encryption constant."""
        result = []
        for event in found:
            public = {'id': self._grave_rev(f"{event['kind']}|{event['at']}|{event['key']}"), 'kind': event['kind']}
            if event['kind'] == 'stage':
                public.update(name=event['stage']['name'][:60], cap=event['stage']['cap'])
            else:
                mon = event['pokemon']
                level = mon.get('level')
                public.update(nickname=str(mon.get('nickname') or mon.get('species') or '')[:40], species=str(mon.get('species') or '')[:40],
                              route=str(mon.get('met_location') or '')[:60], egg=mon.get('egg') is True,
                              level=level if type(level) is int and 1 <= level <= 100 else None, image_rev=self._grave_rev(event['key']))
            result.append(public)
        return result
