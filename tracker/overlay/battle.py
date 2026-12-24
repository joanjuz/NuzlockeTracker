"""Battle in progress for the optional OBS source.

Same rule as the «Combate» tab: of the rival, only what it has already shown. The
player's own unused moves and exact HP are left out too: a stream may be watched by the rival.
"""
from __future__ import annotations

from typing import Any

MAX_SIDE = 2  # Both Pokémon of a double battle.
MAX_MOVES = 4

Pokemon = dict[str, Any]


class BattleSourceMixin:
    def _grave_rev(self, key: str) -> str:
        raise NotImplementedError

    def _battle_rev(self, pokemon: Pokemon) -> str:
        """Public id of the picture, served by the same route as the graveyard."""
        return self._grave_rev(f"battle|{pokemon['species_id']}|{pokemon.get('form') or 0}")

    def _battle_side(self, side: Any, nicknames: dict[Any, str]) -> list[Pokemon]:
        result = []
        for p in (side or [])[:MAX_SIDE]:
            percent = p.get('hp_percent')
            if percent is None:
                hp, maximum = p.get('hp') or 0, p.get('max_hp') or 0
                percent = max(1, round(100 * hp / maximum)) if hp > 0 and maximum > 0 else 0
            used = [m for m in p.get('moves') or [] if 'pp' not in m or m.get('uses')]
            result.append({
                'name': str(nicknames.get(p.get('identity')) or p.get('species') or '')[:40],
                'level': p.get('level'), 'types': [str(t)[:12] for t in (p.get('types') or [])[:2]],
                'hp_percent': max(0, min(100, percent)), 'image_rev': self._battle_rev(p),
                'moves': [{'name': str(m.get('name') or '')[:40], 'type': str(m.get('type') or '')[:12]} for m in used[-MAX_MOVES:]],
            })
        return result

    def _battle_public(self, battle: Any, party: list[Any]) -> dict[str, Any] | None:
        if not isinstance(battle, dict) or not battle.get('open'):
            return None
        nicknames = {p.get('encryption_constant'): str(p.get('nickname') or '') for p in party if isinstance(p, dict)}
        return {'mine': self._battle_side(battle.get('mine'), nicknames), 'rival': self._battle_side(battle.get('rival'), {})}

    def _battle_entry_for(self, battle: Any, rev: str) -> Pokemon | None:
        """The Pokémon behind a public id, only while it is fighting."""
        if not isinstance(battle, dict) or not battle.get('open'):
            return None
        for p in (*(battle.get('mine') or []), *(battle.get('rival') or [])):
            if self._battle_rev(p) == rev:
                return {'species_id': p['species_id'], 'form': p.get('form') or 0, 'species': p.get('species')}
        return None
