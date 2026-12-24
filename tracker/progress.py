"""Local, durable run annotations; independent of emulator and browser sessions."""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .level_stages import _LEVEL_CAPS_ISOLATED, LevelStagesMixin, validated_level_caps
from .timeline import note_reading, validated_timeline

ORIGIN_CATEGORIES = ('route', 'fossil', 'gift', 'egg', 'trade')
ORIGIN_KEY_PATTERN = re.compile(r'[0-9]{1,3}:[0-9]{1,10}\Z')
MAX_ENCOUNTERS = 1200
# Pokémon dict from tracker/pokemon.py and the persisted history (JSON).
Pokemon = Mapping[str, Any]
JSONDict = dict[str, Any]
# Identity and encounter place only: never persist a full PK7 or expose ROM bytes.
ENCOUNTER_FIELDS = ('species_id', 'species', 'nickname', 'origin_version',
                    'encryption_constant', 'met_location_id', 'met_location',
                    'egg_location_id', 'egg')


def origin_category(pokemon: Pokemon, overrides: Mapping[str | None, str] | None = None) -> str:
    """Conservative classification; never infer a fossil/gift from species or location.

    The game preserves the egg acquisition location even after hatching.
    All other mechanisms need an explicit override from the player.
    """
    key = pokemon_key(pokemon)
    chosen = (overrides or {}).get(key)
    if chosen is not None and chosen in ORIGIN_CATEGORIES:
        return chosen
    if pokemon.get('egg') is True or (
        type(pokemon.get('egg_location_id')) is int
        and pokemon['egg_location_id'] > 0
    ):
        return 'egg'
    return 'route'


def pokemon_key(p: Pokemon) -> str | None:
    # EC stays unchanged when a Pokémon evolves, is renamed or changes slots.
    ec = p.get('encryption_constant')
    if type(ec) is not int:
        return None
    return f"{p.get('origin_version', 33)}:{ec}"


class RunProgress(LevelStagesMixin):
    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        # recovered_from: None (normal load), 'backup' or 'empty' after a
        # corrupt file was quarantined. dirty: in-memory changes not on disk.
        self.recovered_from: str | None = None
        self.dirty = False
        self.last_save_error: str | None = None
        # Only a file this instance loaded or wrote may become the .bak copy.
        self.disk_verified = False
        # True when this load moved a damaged level-caps block aside (the rest loaded normally).
        self.level_caps_isolated = False
        self.data: JSONDict = self.empty_data()
        if self.path.exists():
            # OSError while reading (locked file) propagates on purpose:
            # starting empty would later overwrite a valid history.
            raw = self.path.read_bytes()
            try:
                self.data = self.validated(json.loads(raw.decode('utf-8')))
                self.disk_verified = True
            except (ValueError, TypeError, AttributeError, RecursionError):
                self.quarantine()
                backup = self.load_backup()
                self.recovered_from = 'empty' if backup is None else 'backup'
                self.data = self.validated(self.empty_data()) if backup is None else backup
                self.level_caps_isolated = bool(self.data.pop(_LEVEL_CAPS_ISOLATED, False))
                self.persist()
        else:
            self.data = self.validated(self.data)
        self.level_caps_isolated = bool(self.data.pop(_LEVEL_CAPS_ISOLATED, False)) or self.level_caps_isolated

    @staticmethod
    def empty_data() -> JSONDict:
        return {'deaths': {}, 'missed_routes': [], 'origins': {}, 'encounters': {}, 'route_marks': {}, 'traded_routes': []}

    @property
    def backup_path(self) -> Path:
        return self.path.with_name(self.path.name + '.bak')

    def quarantine(self) -> None:
        """Keep the damaged file for manual inspection; never delete it."""
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        target = self.path.with_name(f'{self.path.name}.corrupt-{stamp}')
        counter = 1
        while target.exists():
            target = self.path.with_name(f'{self.path.name}.corrupt-{stamp}-{counter}')
            counter += 1
        try:
            os.replace(self.path, target)
        except OSError:
            try:
                shutil.copy2(self.path, target)
            except OSError:
                pass

    def load_backup(self) -> JSONDict | None:
        try:
            return self.validated(json.loads(self.backup_path.read_text(encoding='utf-8')))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            return None

    @staticmethod
    def validated(data: Any) -> JSONDict:
        """Return the normalized history or raise ValueError/TypeError."""
        if not isinstance(data, dict):
            raise ValueError('El registro de la aventura no tiene un formato válido.')
        if not isinstance(data.get('deaths'), dict) or not isinstance(data.get('missed_routes'), list):
            raise ValueError('El registro de la aventura no tiene un formato válido.')
        origins = data.setdefault('origins', {})
        if not isinstance(origins, dict) or any(
            not isinstance(key, str) or re.fullmatch(r'[0-9]{1,3}:[0-9]{1,10}', key) is None or
            value not in ORIGIN_CATEGORIES for key, value in origins.items()
        ):
            raise ValueError('Clasificaciones de origen inválidas')
        encounters = data.setdefault('encounters', {})
        marks = data.setdefault('route_marks', {})
        if (not isinstance(encounters, dict) or len(encounters) > MAX_ENCOUNTERS or
            not isinstance(marks, dict) or len(marks) > MAX_ENCOUNTERS):
            raise ValueError('Historial de rutas inválido')
        for key, member in encounters.items():
            if (not isinstance(key, str) or ORIGIN_KEY_PATTERN.fullmatch(key) is None
                or not isinstance(member, dict) or
                type(member.get('species_id')) is not int or
                not 1 <= member['species_id'] <= 1025):
                raise ValueError('Registro de encuentro inválido')
        for key, mark in marks.items():
            if (not isinstance(key, str) or ORIGIN_KEY_PATTERN.fullmatch(key) is None
                or not isinstance(mark, dict) or mark.get('kind') not in ('trade', 'fossil')
                or not isinstance(mark.get('pokemon'), dict)
                or type(mark['pokemon'].get('species_id')) is not int
                or not 1 <= mark['pokemon']['species_id'] <= 1025):
                raise ValueError('Marca de ruta inválida')
        traded = data.setdefault('traded_routes', [])
        if (not isinstance(traded,list) or len(traded)>200 or any(
            not isinstance(route,str) or not route.isdigit() or len(route)>10
            for route in traded)):
            raise ValueError('Rutas intercambiadas inválidas')
        baseline = data.setdefault('full_scan_baseline', {})
        if not isinstance(baseline,dict) or len(baseline)>MAX_ENCOUNTERS or any(
            not isinstance(key,str) or ORIGIN_KEY_PATTERN.fullmatch(key) is None
            or (value is not None and (type(value) is not int or not 0<=value<=0xffffffff))
            for key,value in baseline.items()):
            raise ValueError('Lectura histórica de cajas inválida')
        if 'timeline' in data:
            timeline = validated_timeline(data.pop('timeline'))
            if timeline is not None:
                data['timeline'] = timeline
        data.setdefault('revived_pending', [])
        data.setdefault('death_count', len(data['deaths']))
        RunProgress.isolate_level_caps(data)
        result: JSONDict = data
        return result

    @staticmethod
    def isolate_level_caps(data: JSONDict) -> None:
        """A damaged level-caps block never quarantines deaths, encounters or routes.

        It is moved aside unchanged (``level_caps_rejected``) for manual
        inspection and the rest of the history loads normally.
        """
        if 'level_caps' not in data:
            return
        if data['level_caps'] is None:
            del data['level_caps']
            return
        try:
            data['level_caps'] = validated_level_caps(data['level_caps'])
        except (ValueError, TypeError, KeyError, AttributeError):
            data['level_caps_rejected'] = {'rejected_at': datetime.now(timezone.utc).isoformat(),
                                           'data': data.pop('level_caps')}
            data[_LEVEL_CAPS_ISOLATED] = True

    @staticmethod
    def encounter_record(p: Any) -> JSONDict | None:
        if not isinstance(p, dict) or p.get('checksum_valid') is not True:
            return None
        key = pokemon_key(p)
        if (key is None or ORIGIN_KEY_PATTERN.fullmatch(key) is None or
            type(p.get('species_id')) is not int or not 1 <= p['species_id'] <= 1025
            or type(p.get('met_location_id')) is not int):
            return None
        return {field: copy.deepcopy(p[field]) for field in ENCOUNTER_FIELDS if field in p}

    def remember(self, party: list[Any] | None, boxes: Mapping[str, list[Any]] | None) -> bool:
        """Remember genuine, verified encounters across PC reads and trades.

        A missing Pokémon is not declared traded: the user must confirm that.
        """
        known = self.data['encounters']
        members = [*(party or []), *(p for box in (boxes or {}).values() for p in box)]
        in_party = [key for p in party or [] if self.encounter_record(p) and (key := pokemon_key(p))]
        in_boxes = {int(number): [key for p in box if self.encounter_record(p) and (key := pokemon_key(p))]
                    for number, box in (boxes or {}).items() if str(number).isdigit()}
        changed = note_reading(self.data, in_party, in_boxes, set(known), not known and not self.data['deaths'])
        for p in members:
            record = self.encounter_record(p)
            if record is None:
                continue
            key = pokemon_key(p)
            if key not in known and len(known) >= MAX_ENCOUNTERS:
                continue
            if known.get(key) != record:
                known[key] = record
                changed = True
        if changed:
            self.persist()
        return changed

    def observe_full_scan(self, party: Any, boxes: Any, box_count: int = 32) -> bool:
        """Auto-confirm only 1-for-1 trade-like replacements after TWO full verified scans.

        Neither moving to another box nor disappearing from a partial PC scan
        is proof. A different OT on the incoming Pokémon is additional evidence;
        without it, leave a human decision in the route tile.
        """
        if (box_count not in (18,24,31,32,40) or not isinstance(boxes,dict)
            or set(boxes)!={str(i) for i in range(1,box_count+1)}
            or any(not isinstance(v,list) or len(v)!=30 for v in boxes.values())
            or not isinstance(party,list) or len(party)!=6):
            return False
        current: dict[str, int | None] = {}
        for p in [*party,*(mon for box in boxes.values() for mon in box)]:
            rec=self.encounter_record(p)
            if rec is None:
                if p is not None:
                    return False
                continue
            key=pokemon_key(p)
            assert key is not None  # encounter_record() guarantees an identity.
            if key in current and current[key]!=p.get('ot_id'):
                return False
            ot=p.get('ot_id')
            current[key]=ot if type(ot) is int and 0<=ot<=0xffffffff else None
        previous: dict[str, int | None] = self.data.get('full_scan_baseline',{})
        if previous==current:
            return False
        if not previous:
            self.data['full_scan_baseline']=current
            self.persist()
            return False
        removed=set(previous)-set(current)
        arrived=set(current)-set(previous)
        ot_counts=Counter(ot for ot in previous.values() if ot is not None)
        owner=None
        if ot_counts:
            common=ot_counts.most_common(2)
            if common[0][1]>=2 and (len(common)==1 or common[0][1]>common[1][1]):
                owner=common[0][0]
        marked=False
        if len(removed)==1 and len(arrived)==1 and owner is not None:
            gone=next(iter(removed));new=next(iter(arrived))
            # A real trade replaces our Pokémon with one from a different OT.
            if (previous[gone]==owner and current[new] is not None
                and current[new]!=owner and gone not in self.data['deaths']
                and gone not in self.data['route_marks']
                and self.data['origins'].get(gone,'route')=='route'):
                record=self.data['encounters'].get(gone)
                if record:
                    self.mark_route({**record,'checksum_valid':True},'trade',source='auto')
                    # The new Pokémon is the counterpart of the 1-for-1 trade.
                    # Keep its original encounter location but group it as received.
                    incoming=self.data['encounters'].get(new)
                    if incoming:
                        self.set_origin(incoming,'trade')
                    marked=True
        self.data['full_scan_baseline']=current
        self.persist()
        return marked

    def set_traded_route(self, route: str, traded: bool) -> bool:
        routes=set(self.data['traded_routes'])
        prior_misses=list(self.data['missed_routes'])
        if traded:
            routes.add(route)
            # An encounter cannot be both missed and exchanged in the UI.
            self.data['missed_routes']=[r for r in prior_misses if r!=route]
        else:
            routes.discard(route)
        value=sorted(routes,key=int)
        current: list[str] = self.data['traded_routes']
        changed=(value!=current or
                 prior_misses!=self.data['missed_routes'])
        if changed:
            self.data['traded_routes']=value
            self.persist()
        return changed

    def mark_route(self, pokemon: Pokemon, kind: str, source: str = 'manual') -> bool:
        """Mark the route of an OUTGOING trade or a fossil; reversible."""
        if kind not in ('trade','fossil') or source not in ('manual','auto'):
            raise ValueError('Tipo u origen de marca inválido')
        record = self.encounter_record(pokemon)
        if record is None:
            raise ValueError('El Pokémon no tiene una lectura válida')
        key = pokemon_key(pokemon)
        marks = self.data['route_marks']
        value = {'kind': kind, 'pokemon': record, 'source': source,
                 'recorded_at': datetime.now(timezone.utc).isoformat()}
        if key not in marks and len(marks) >= MAX_ENCOUNTERS:
            raise ValueError('El historial de rutas está lleno')
        if marks.get(key, {}).get('kind') == kind:
            return False
        marks[key] = value
        self.persist()
        return True

    def clear_route_mark(self, key: str) -> bool:
        if key not in self.data['route_marks']:
            return False
        del self.data['route_marks'][key]
        self.persist()
        return True

    def observe(self, party: list[Any]) -> bool:
        changed = False
        for p in party:
            if not p or p.get('egg') or p.get('checksum_valid') is not True:
                continue
            key = pokemon_key(p)
            if key is None or key in self.data['deaths']:
                continue
            if key in self.data['revived_pending']:
                # A manual revive must not count the same ongoing faint again.
                if (p.get('hp') or 0) > 0 and (p.get('max_hp') or 0) >= p['hp']:
                    self.data['revived_pending'].remove(key)
                    changed = True
                continue
            if p.get('hp') == 0 and (p.get('max_hp') or 0) > 0:
                self.data['death_count'] += 1
                self.data['deaths'][key] = {
                    'pokemon': copy.deepcopy(p),
                    'recorded_at': datetime.now(timezone.utc).isoformat(),
                }
                changed = True
        if changed:
            self.persist()
        return changed

    def mark_dead(self, pokemon: Pokemon, source: str = 'manual') -> bool:
        """Record a death, distinguishing a partner response from a new loss.

        Soul Link responses still count as deaths, but must not trigger
        reciprocal notifications when the partner fetches this snapshot.
        """
        if source not in ('manual', 'soullink-response'):
            raise ValueError('Origen de muerte inválido')
        key = pokemon_key(pokemon)
        if key is None or key in self.data['deaths']:
            return False
        self.data['death_count'] += 1
        self.data['deaths'][key] = {
            'pokemon': copy.deepcopy(pokemon),
            'recorded_at': datetime.now(timezone.utc).isoformat(),
            'source': source,
        }
        # A manual death overrides any temporary revive safeguard.
        if key in self.data['revived_pending']:
            self.data['revived_pending'].remove(key)
        self.persist()
        return True

    def revive(self, key: str, decrement_counter: bool = False) -> None:
        if key not in self.data['deaths']:
            return
        del self.data['deaths'][key]
        if decrement_counter:
            self.data['death_count'] = max(0, self.data['death_count'] - 1)
        if key not in self.data['revived_pending']:
            self.data['revived_pending'].append(key)
        self.persist()

    def set_origin(self, pokemon: Pokemon, category: str) -> bool:
        """Persistent per-Pokémon classification; 'auto' resets the override."""
        if category != 'auto' and category not in ORIGIN_CATEGORIES:
            raise ValueError('Categoría de obtención inválida')
        key = pokemon_key(pokemon)
        if key is None:
            raise ValueError('Pokémon sin identidad válida')
        overrides = self.data['origins']
        before = overrides.get(key)
        if category == 'auto':
            overrides.pop(key, None)
        else:
            overrides[key] = category
        if before != overrides.get(key):
            self.persist()
            return True
        return False

    def set_miss(self, route: str, missed: bool) -> None:
        routes = set(self.data['missed_routes'])
        if missed:
            routes.add(route)
        else:
            routes.discard(route)
        value = sorted(routes)
        if value != self.data['missed_routes']:
            self.data['missed_routes'] = value
            self.persist()

    def save(self) -> None:
        """Atomic, durable write. Raises OSError; mutators use persist()."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.tmp')
        try:
            with open(temporary, 'w', encoding='utf-8') as handle:
                handle.write(json.dumps(self.data, ensure_ascii=False))
                handle.flush()
                os.fsync(handle.fileno())
            if self.disk_verified and self.path.is_file():
                # Best effort: keep the previous good version. A failing
                # backup must not block saving the current history.
                backup_tmp = self.backup_path.with_name(self.backup_path.name + '.tmp')
                try:
                    shutil.copy2(self.path, backup_tmp)
                    os.replace(backup_tmp, self.backup_path)
                except OSError:
                    try:
                        backup_tmp.unlink(missing_ok=True)
                    except OSError:
                        pass
            os.replace(temporary, self.path)
        except BaseException:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        self.disk_verified = True
        self.dirty = False
        self.last_save_error = None

    def persist(self) -> bool:
        """Save without propagating disk errors.

        The change stays in memory and is marked dirty; flush() (called by
        the service) retries it. Deaths are never counted twice because the
        in-memory record is what later observations compare against.
        """
        try:
            self.save()
            return True
        except OSError as exc:
            self.dirty = True
            self.last_save_error = str(exc)[:200]
            return False

    def flush(self) -> bool:
        """Retry a pending save. Returns True when nothing is left unsaved."""
        if not self.dirty:
            return True
        return self.persist()
