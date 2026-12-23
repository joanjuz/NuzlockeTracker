"""Recent events for the optional OBS alerts source."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from ..timeline import events, parse_date

RECENT_SECONDS = 20
MAX_EVENTS = 8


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
