"""Read-only access to the party and boxes of a DS or Switch game.

Every address is accepted only after the encrypted Pokémon there pass their own
checksum, so a wrong guess gives an error, never an invented team.
"""
from __future__ import annotations

import struct
import time
from collections.abc import Callable, Iterator
from typing import Any

from tracker.battle_records import GEN4_IDENTITY, GEN4_LENGTH, GEN5_LENGTH, Record, decode_gen4, decode_gen5
from tracker.process_memory import DiscoveryCancelled, DiscoveryError, WindowsProcess

from .battle_moves import Layout, Slots, find_layout, read_slots
from .games import GAMES, MultiGame
from .structures import DS_PARTY, DS_STORED, NX_PARTY, NX_STORED, InvalidPokemon, decode_ds, decode_pk8

SLOTS = 30
Box = list[dict[str, Any] | None]
Cancel = Callable[[], object] | None
Battle = tuple[tuple[int, int], ...]   # (address, identity) of every Pokémon in battle
# Slots that fail the same way twice are bad eggs left by the game or a tool.
MAX_DAMAGED = 6


class GameReader:
    game: MultiGame
    process: Any
    in_battle = False
    # Both sides of the battle, for the «Combate» tab; None outside a battle or where it is not read.
    battle: dict[str, Any] | None = None
    # Switch: whether the moves were found in the last battle. No Pokémon data; for the diagnostic.
    battle_note: dict[str, Any] | None = None
    _battle_over: Battle | None = None
    _last_saved: tuple[Any, ...] = ()
    _going = False

    def party(self) -> Box:
        raise NotImplementedError

    def _box_slots(self, number: int) -> tuple[int, int, int]:
        """(address, distance between slots, bytes used per slot)"""
        raise NotImplementedError

    def _decode(self, raw: bytes, slot: int) -> dict[str, Any] | None:
        raise NotImplementedError

    def read(self, address: int, length: int) -> bytes:
        raise NotImplementedError

    def twice(self, address: int, length: int) -> bytes:
        data = self.read(address, length)
        if data != self.read(address, length):
            raise ValueError('Los datos cambiaron durante la lectura; vuelve a leer.')
        return data

    def box(self, number: int) -> tuple[Box, int]:
        """The thirty slots of a box and how many are damaged in the game itself."""
        if type(number) is not int or not 1 <= number <= self.game.boxes:
            raise ValueError(f'Número de caja inválido: usa 1 a {self.game.boxes}.')
        address, stride = self._box_slots(number)[:2]
        data = self.twice(address, stride * SLOTS)
        members: Box = []
        damaged = 0
        for i in range(SLOTS):
            try:
                members.append(self._decode(data[i * stride:(i + 1) * stride], i + 1))
            except InvalidPokemon:
                members.append(None)
                damaged += 1
        if damaged > MAX_DAMAGED:
            raise ValueError(f'La caja {number} no contiene datos válidos.')
        return members, damaged

    def identify(self) -> str:
        return f'Windows · PID {self.process.pid} · {self.game.name}'

    def _with_battle_hp(self, party: Box, battle: Battle, health: dict[int, tuple[int, int]]) -> Box:
        """The saved party keeps its HP until the battle ends: show the battle's own."""
        self.in_battle = self._going = False
        if not self._battle_goes_on(party, battle):
            return party
        self._going = True  # Even when no HP can be used, as with a Pokémon in Dynamax.
        for member in party:
            found = health.get(member['encryption_constant']) if member else None
            if found and self._same_maximum(member['max_hp'], found[1]):
                member['hp'], member['max_hp'] = found
                self.in_battle = True
        return party

    @staticmethod
    def _same_maximum(saved: int, fighting: int) -> bool:
        """A level gained during the battle raises it a little; Dynamax, by half at least."""
        return saved <= fighting <= saved + max(5, saved // 10)

    @staticmethod
    def _known_moves(member: dict[str, Any]) -> list[tuple[int, int]]:
        return [(move, pp) for move, pp in zip(member['moves'], member['move_pp']) if move]

    FIRST_RIVAL = 12  # 0-5 the player's, 6-11 an ally's

    def _switch_sides(self, records: list[Record]) -> dict[str, Any] | None:
        """Who is in the field is not known: the last one to use a move, or the only one there is."""
        mine = [r for r in records if r['key'][0] < 6]
        rival = [r for r in records if r['key'][0] >= self.FIRST_RIVAL]
        if not mine or not rival:
            return None
        for side in (mine, rival):
            if len(side) == 1:
                side[0]['active'] = True
        return {'verified': False, 'mine': mine, 'rival': rival}

    def _battle_goes_on(self, party: Box, battle: Battle) -> bool:
        current = tuple((p['hp'], *p.get('move_pp', ())) for p in party if p)
        # Once the saved party changes the battle is over, even if its records remain.
        if battle and battle != self._battle_over and self._last_saved and current != self._last_saved:
            self._battle_over = battle
        self._last_saved = current
        return bool(battle) and battle != self._battle_over

    def resume(self) -> None:
        pass  # No debugger: the emulator is never paused.

    def close(self) -> None:
        self.process.close()


class DesmumeReader(GameReader):
    """DeSmuME keeps the DS main RAM inside the executable's own data section."""
    RAM = 0x02000000
    SIZE = 0x400000
    HEADER = 0x3FFE00      # copy of the cartridge header the firmware leaves in RAM
    CHIP_IDS = (0x3FF800, 0x3FFC00)

    def __init__(self, game: MultiGame, process: Any, cancel: Cancel = None) -> None:
        self.game, self.process, self.cancel = game, process, cancel
        self.size = DS_PARTY[game.generation]
        self.party_address: int | None = None
        self.base = self._find_ram()
        self._check_title()
        self._locate()

    def _find_ram(self) -> int:
        # The executable's own data first: that is where the console RAM is.
        others = list(self.process.regions())
        images = [region for region in self.process.regions(images=True) if region not in others]
        for start, size in images + others:
            if size < self.SIZE:
                continue
            tail = b''
            for offset in range(0, size, 0x100000):
                if self.cancel and self.cancel():
                    raise DiscoveryCancelled('Búsqueda cancelada por una nueva solicitud.')
                try:
                    data = self.process.read(start + offset, min(0x100000, size - offset))
                except DiscoveryError:
                    tail = b''
                    continue
                block = tail + data
                position = block.find(b'POKEMON ')
                while position >= 0:
                    base = start + offset - len(tail) + position - self.HEADER
                    if self._is_ram(base):
                        return base
                    position = block.find(b'POKEMON ', position + 1)
                tail = block[-7:]
        raise DiscoveryError('No se encontró ningún juego de Pokémon cargado en DeSmuME.')

    def _is_ram(self, base: int) -> bool:
        """The emulator holds other copies of the header; only in the real RAM
        does the firmware leave the cartridge chip id twice."""
        try:
            first, second = (self.process.read(base + offset, 4) for offset in self.CHIP_IDS)
        except DiscoveryError:
            return False
        return first == second and first not in (bytes(4), b'\xff' * 4)

    def _check_title(self) -> None:
        code = self.process.read(self.base + self.HEADER + 12, 3).decode('ascii', 'replace')
        if code != self.game.code:
            other = next((g.name for g in GAMES.values() if g.code == code and not g.base_game), None)
            raise ValueError('El emulador tiene abierto ' + (other or f'otro juego ({code})') + '. Selecciona el juego correcto.')

    def read(self, address: int, length: int) -> bytes:
        if not self.RAM <= address or address + length > self.RAM + self.SIZE:
            raise ValueError('Lectura fuera de la RAM de la consola.')
        if not self.process.alive():
            raise DiscoveryError('El emulador se cerró.')
        return self.process.read(self.base + address - self.RAM, length)

    def _parse_party(self, data: bytes) -> Box:
        capacity, count = struct.unpack_from('<2I', data)
        if capacity != 6 or not 1 <= count <= 6:
            raise ValueError('Equipo no disponible.')
        party: Box = []
        for i in range(count):
            start = 8 + i * self.size
            member = decode_ds(data[start:start + self.size], i + 1, self.game.generation)
            if member is None:
                raise ValueError('Equipo incompleto.')
            party.append(member)
        return party + [None] * (6 - count)

    def _candidates(self, ram: bytes) -> Iterator[int]:
        length = 8 + 6 * self.size
        for count in range(1, 7):
            pattern = struct.pack('<2I', 6, count)
            position = ram.find(pattern)
            while position >= 0:
                if position % 4 == 0 and position + length <= len(ram):
                    try:
                        self._parse_party(ram[position:position + length])
                        yield self.RAM + position + 8
                    except ValueError:
                        pass
                position = ram.find(pattern, position + 1)

    def _locate(self) -> None:
        """Rivals use the same party structure: keep the one with valid boxes next to it."""
        self.party_address = None
        ram = b''.join(self.read(self.RAM + offset, 0x10000) for offset in range(0, self.SIZE, 0x10000))
        for address in self._candidates(ram):
            self.party_address = address
            try:
                damaged = sum(self.box(number)[1] for number in range(1, self.game.boxes + 1))
            except ValueError:
                continue
            if damaged <= MAX_DAMAGED:
                return
        self.party_address = None
        raise ValueError('No se encontró tu equipo. Continúa la partida con al menos un Pokémon.')

    # Label Gen5 leaves on the battle record of each Pokémon, and the fields after it.
    BATTLE_LABEL = b'btl_pokeparam.c\0'
    RECORD = 0x18  # from the label

    def _battle_records(self) -> tuple[Battle, dict[int, tuple[int, int]], dict[str, Any] | None]:
        """Who is fighting, (HP, maximum) of the player's Pokémon by personality value, and both sides."""
        ram = self.read(self.RAM + 0x200000, 0x200000)
        origin = self.RAM + 0x200000
        word = lambda address: struct.unpack_from('<I', ram, address - origin)[0]  # noqa: E731
        inside = lambda address: origin <= address <= origin + len(ram) - 0x40     # noqa: E731
        everyone, health = [], {}
        places: dict[int, int] = {}
        position = ram.find(self.BATTLE_LABEL)
        while position >= 0:
            label = origin + position
            position = ram.find(self.BATTLE_LABEL, position + 1)
            block = label - 0x14
            if not inside(block) or not inside(label + 0x40) or ram[block - origin:block - origin + 2] != b'DU':
                continue  # Not an allocated block of the game's heap.
            following, pokemon = word(block + 12), word(label + 0x18)
            if not inside(following) or word(following + 8) != block or not inside(pokemon):
                continue
            maximum, hp = struct.unpack_from('<2H', ram, label + 0x26 - origin)
            identity = word(pokemon)
            everyone.append((label, identity))
            places.setdefault(ram[label + 0x31 - origin], label + self.RECORD)
            # 0-5 are the player's; the game keeps a second copy that runs ahead of the screen.
            if ram[label + 0x31 - origin] < 6 and 0 < maximum <= 999 and hp <= maximum:
                health.setdefault(identity, (hp, maximum))
        return tuple(everyone), health, self._sides(ram, origin, places)

    def _sides(self, ram: bytes, origin: int, places: dict[int, int]) -> dict[str, Any] | None:
        """Records of both sides in Generation 5; ``places`` has the address of each battle number."""
        sides: dict[str, Any] = {'verified': True, 'mine': [], 'rival': []}
        fighting = self._in_field(ram, origin, set(places.values()))
        for number, address in sorted(places.items()):
            start = address - origin
            if self.FIRST_RIVAL > number > 5 or start + GEN5_LENGTH > len(ram):
                continue
            record = decode_gen5(ram[start:start + GEN5_LENGTH])
            if record is None:
                continue
            real, disguise = struct.unpack_from('<2I', ram, start)
            identity = struct.unpack_from('<I', ram, real - origin)[0]
            # Illusion: the screen shows another Pokémon of the team until it is hit.
            for pointer in (disguise if number >= self.FIRST_RIVAL else 0, real):
                shown = self._stored(ram, pointer - origin)
                if shown is not None and pointer == disguise:
                    record.update(species_id=shown['species_id'], form=shown['form'], types=None)
                    break
                if shown is not None and shown['species_id'] == record['species_id']:
                    record['form'] = shown['form']
            record.update(key=(number, identity), identity=identity, active=address in fighting)
            sides['mine' if number < 6 else 'rival'].append(record)
        return sides if sides['mine'] and sides['rival'] else None

    @staticmethod
    def _stored(ram: bytes, start: int) -> dict[str, Any] | None:
        if not 0 <= start <= len(ram) - DS_STORED:
            return None
        try:
            return decode_ds(ram[start:start + DS_STORED], 1, 5)
        except InvalidPokemon:
            return None

    @staticmethod
    def _in_field(ram: bytes, origin: int, records: set[int]) -> set[int]:
        """Each trainer has six pointers and a count; the first one is the Pokémon in the field."""
        found = set()
        for record in records:
            pattern = struct.pack('<I', record)
            position = ram.find(pattern)
            while position >= 0:
                if position % 4 == 0 and position + 28 <= len(ram):
                    *team, count = struct.unpack_from('<7I', ram, position)
                    if 1 <= count <= 6 and records.issuperset(team[:count]) and not any(team[count:]):
                        found.add(record)
                        break
                position = ram.find(pattern, position + 1)
        return found

    # Generation 4 only keeps a record of the Pokémon in the field: player, rival, and
    # in double battles the second of each. Its place depends on the game and language,
    # so it is found by the identity of a Pokémon of the team.
    FIELD_SEARCH_SECONDS = 2.0
    _field_at: int | None = None
    _next_field_search = 0.0
    # During a battle the game works on a copy of the whole team, bench included.
    _copies: tuple[int, ...] = ()
    _next_copy_search = 0.0
    _following: int | None = None
    # The field and the copy change a moment apart: keep the last good reading meanwhile.
    HOLD_READINGS = 3
    _health: dict[int, tuple[int, int]] = {}
    _held = 0

    def _field(self, data: bytes, party: Box) -> tuple[Battle, dict[str, Any]] | None:
        team = {p['encryption_constant']: p for p in party if p}
        everyone, sides = [], {'verified': True, 'mine': [], 'rival': []}  # type: ignore[var-annotated]
        for place in range(4):
            raw = data[place * GEN4_LENGTH:(place + 1) * GEN4_LENGTH]
            record: Record | None = decode_gen4(raw)
            identity = struct.unpack_from('<I', raw, GEN4_IDENTITY)[0]
            own = team.get(identity)
            if record is None or place == 0 and not record['transformed'] and (own is None or own['max_hp'] != record['max_hp']):
                if place < 2:
                    return None
                continue
            if place == 2 and own is None and not record['transformed']:
                continue  # An ally's.
            everyone.append((place, identity))
            record.update(key=identity, identity=identity, active=True)
            sides['rival' if place % 2 else 'mine'].append(record)
        return tuple(everyone), sides

    def _read_field(self, party: Box) -> tuple[Battle, dict[str, Any]] | None:
        length = 4 * GEN4_LENGTH
        if self._field_at is not None:
            try:
                found = self._field(self.twice(self._field_at, length), party)
            except ValueError:
                return None  # Changed between both readings.
            if found:
                return found
        if time.monotonic() < self._next_field_search:
            return None
        self._next_field_search = time.monotonic() + self.FIELD_SEARCH_SECONDS
        ram = self.read(self.RAM, self.SIZE)
        for member in party:
            pattern = struct.pack('<I', member['encryption_constant']) if member else b''
            position = ram.find(pattern) if pattern else -1
            while position >= 0:
                start = position - GEN4_IDENTITY
                if position % 4 == 0 and 0 <= start <= len(ram) - length:
                    found = self._field(ram[start:start + length], party)
                    if found and not found[1]['mine'][0]['transformed']:
                        self._field_at = self.RAM + start
                        return found
                position = ram.find(pattern, position + 1)
        return None

    def _fighting_copy(self, address: int, party: Box, mine: list[Record]) -> dict[int, tuple[int, int]] | None:
        """HP by personality value, if the copy is of this team and agrees with who is in the field."""
        try:
            copy = [p for p in self._parse_party(self.twice(address - 8, 8 + 6 * self.size)) if p]
        except ValueError:
            return None
        health = {p['encryption_constant']: (p['hp'], p['max_hp']) for p in copy}
        if health.keys() != {p['encryption_constant'] for p in party if p}:
            return None
        known = {p['encryption_constant']: [(m, pp) for m, pp in zip(p['moves'], p['move_pp']) if m] for p in copy}
        for record in mine:
            identity = record['identity']
            if record['transformed'] or identity not in health:
                continue
            if health[identity][0] != record['hp'] or known[identity] != [(m, pp) for m, pp, _ in record['moves']]:
                return None
        return health

    def _team_health(self, party: Box, mine: list[Record]) -> dict[int, tuple[int, int]]:
        """Old copies of finished battles stay in memory: only one that follows the field is used."""
        saved = {p['encryption_constant']: (p['hp'], p['max_hp']) for p in party if p}
        for _ in range(2):
            valid = {}
            for address in self._copies:
                health = self._fighting_copy(address, party, mine)
                if health is not None:
                    valid[address] = health
            changed = [address for address, health in valid.items() if health != saved]
            if self._following not in valid:
                self._following = changed[0] if changed else None
            if self._following is not None:
                return valid[self._following]
            if valid:
                return saved  # Nothing has happened yet: every copy still says the same.
            if time.monotonic() < self._next_copy_search:
                break
            self._next_copy_search = time.monotonic() + self.FIELD_SEARCH_SECONDS
            ram = self.read(self.RAM, self.SIZE)
            self._copies = tuple(address for address in self._candidates(ram) if address != self.party_address)
        return {}

    def _with_team_copy(self, party: Box) -> Box:
        """Generation 4: the saved team does not change until the battle ends."""
        before = self._last_saved
        field = self._read_field(party)
        going = self._battle_goes_on(party, field[0] if field else ())
        self.battle = field[1] if going and field else None
        health = self._team_health(party, field[1]['mine']) if going and field else {}
        self._held = 0 if health else self._held + 1
        if health:
            self._health = health
        elif self._held > self.HOLD_READINGS or before and before != self._last_saved:
            self._health, self._following = {}, None
        self.in_battle = bool(self._health)
        for member in party:
            found = self._health.get(member['encryption_constant']) if member else None
            if member and found:
                member['hp'], member['max_hp'] = found
        return party

    def party(self) -> Box:
        party = self._saved_party()
        if self.game.generation == 5:
            everyone, health, sides = self._battle_records()
            self._with_battle_hp(party, everyone, health)
            self.battle = sides if self.in_battle else None
        else:
            self._with_team_copy(party)
        return party

    def _saved_party(self) -> Box:
        if self.party_address is not None:
            try:
                return self._parse_party(self.twice(self.party_address - 8, 8 + 6 * self.size))
            except InvalidPokemon:
                raise  # Encrypted again a moment later; the place is still right.
            except ValueError:
                self.party_address = None
        self._locate()  # The game was reset or a save state was loaded.
        return self._parse_party(self.twice(self.party_address - 8, 8 + 6 * self.size))

    def _box_slots(self, number: int) -> tuple[int, int, int]:
        if self.party_address is None:
            raise ValueError('Equipo no disponible.')
        layout = self.game.layout
        assert layout is not None
        return self.party_address + layout.boxes_from_party + (number - 1) * layout.box_stride, DS_STORED, DS_STORED

    def _decode(self, raw: bytes, slot: int) -> dict[str, Any] | None:
        return decode_ds(raw, slot, self.game.generation)


class RyujinxReader(GameReader):
    """Sword and Shield 1.3.2: fixed distances from the start of the game's heap."""
    PARTY = 0x450C68B0
    BOXES = 0x45075880
    MIN_HEAP = 16 * 1024 ** 2
    # Battle records: 0-5 the player's, 12 onwards the rivals'. The game keeps two
    # copies; the one at the higher address follows the screen, the other runs ahead.
    BATTLE = 0x8FEB5EE8
    BATTLE_STRIDE = 0x7A0
    BATTLE_AREA = (0x8F800000, 0x90800000)
    BATTLE_SEARCH_SECONDS = 5.0
    _layout: Layout | None = None

    def __init__(self, game: MultiGame, process: Any, cancel: Cancel = None) -> None:
        self.game, self.process, self.cancel = game, process, cancel
        self._battle_at = self.BATTLE
        self._next_search = 0.0
        self.heap = self._find_heap()

    def _find_heap(self) -> int:
        for start, size in self.process.regions():
            if self.cancel and self.cancel():
                raise DiscoveryCancelled('Búsqueda cancelada por una nueva solicitud.')
            if size < self.MIN_HEAP:
                continue
            self.heap = start
            try:
                self.party()
                for number in range(1, self.game.boxes + 1):
                    self.box(number)
                return start
            except (DiscoveryError, ValueError):
                continue
        raise DiscoveryError('No se encontró tu equipo en Ryujinx. Continúa la partida con al menos un Pokémon '
                             'y comprueba que el juego sea la versión 1.3.2.')

    def read(self, address: int, length: int) -> bytes:
        """``address`` is relative to the heap."""
        return self.process.read(self.heap + address, length)

    def party(self) -> Box:
        if not self.process.alive():
            raise DiscoveryError('El emulador se cerró.')
        data = self.twice(self.PARTY, 6 * NX_PARTY + 1)
        count = data[-1]
        if not 1 <= count <= 6:
            raise ValueError('Equipo no disponible.')
        party: Box = [decode_pk8(data[i * NX_PARTY:(i + 1) * NX_PARTY], i + 1, self.game.max_species) for i in range(count)]
        if not all(party):
            raise ValueError('Equipo incompleto.')
        saved = {p['encryption_constant']: self._known_moves(p) for p in party if p}
        everyone, health = self._battle_records(party)
        party = self._with_battle_hp(party + [None] * (6 - count), everyone, health)
        self.battle = self._sides(everyone, saved) if self._going else None
        return party

    def _sides(self, everyone: Battle, saved: dict[int, list[tuple[int, int]]]) -> dict[str, Any] | None:
        try:
            rows = [(identity, self.read(at, self.BATTLE_STRIDE)) for at, identity in everyone]
        except DiscoveryError:
            return None
        if self._layout is None:
            self._layout = find_layout([(raw, saved[identity]) for identity, raw in rows if raw[21] < 6 and identity in saved])
            self.battle_note = {'moves_found': self._layout is not None, 'layout': self._layout and list(self._layout)}
        if self._layout is None:
            return None
        records = []
        for identity, raw in rows:
            slots = read_slots(raw, self._layout)
            species, maximum, hp = struct.unpack_from('<3H', raw, 8)
            if slots:
                records.append(_switch_record((raw[21], identity), species, 0, raw[20], hp, maximum, slots))
        return self._switch_sides(records)

    def _battle_table(self, address: int, identities: set[int]) -> tuple[Battle, dict[int, tuple[int, int]]]:
        everyone, health = [], {}
        for index in range(24):
            at = address + index * self.BATTLE_STRIDE
            identity, _, species, maximum, hp, *_, number = struct.unpack('<2I6HBB', self.read(at, 22))
            if number != index or not 0 < species <= self.game.max_species or not 0 < maximum <= 1999 or hp > maximum:
                continue
            everyone.append((at, identity))
            if index < 6 and identity in identities:
                health[identity] = (hp, maximum)
        return (tuple(everyone), health) if health else ((), {})

    def _battle_records(self, party: Box) -> tuple[Battle, dict[int, tuple[int, int]]]:
        identities = {p['encryption_constant'] for p in party if p}
        try:
            found = self._battle_table(self._battle_at, identities)
        except DiscoveryError:
            found = (), {}
        if found[0] or time.monotonic() < self._next_search:
            return found
        self._next_search = time.monotonic() + self.BATTLE_SEARCH_SECONDS
        first = struct.pack('<I', party[0]['encryption_constant'])  # type: ignore[index]
        step = 0x100000
        for offset in range(self.BATTLE_AREA[1] - step, self.BATTLE_AREA[0] - 1, -step):
            try:
                data = self.read(offset, step)
                position = data.rfind(first)
                while position >= 0:
                    found = self._battle_table(offset + position, identities)
                    if found[0]:
                        self._battle_at = offset + position
                        return found
                    position = data.rfind(first, 0, position)
            except DiscoveryError:
                continue
        return (), {}

    def _box_slots(self, number: int) -> tuple[int, int, int]:
        return self.BOXES + (number - 1) * SLOTS * NX_PARTY, NX_PARTY, NX_PARTY

    def _decode(self, raw: bytes, slot: int) -> dict[str, Any] | None:
        return decode_pk8(raw, slot, self.game.max_species, party=False)


class UnityReader(GameReader):
    """Brilliant Diamond and Shining Pearl 1.3.0: objects linked by pointers.

    Every object starts with a pointer to its class, whose name is checked, so
    another version of the game gives an error instead of wrong data.
    """
    FIRST_MODULE = 0x8500000
    MAIN = 0x8504000
    LIMIT = 1 << 39
    PARTY_FIELD, BOXES_FIELD = 0x808, 0xA0

    def __init__(self, game: MultiGame, process: Any, cancel: Cancel = None) -> None:
        self.game, self.process, self.cancel = game, process, cancel
        self.base = self._find_console_memory()
        self.party()
        self.box(1)

    def _find_console_memory(self) -> int:
        """Ryujinx maps the console's addresses in order: look for its first module."""
        for start, size in self.process.regions():
            if self.cancel and self.cancel():
                raise DiscoveryCancelled('Búsqueda cancelada por una nueva solicitud.')
            if size < 0x1000000:
                continue
            self.base = start - self.FIRST_MODULE
            try:
                self._save()
                return self.base
            except (DiscoveryError, ValueError):
                continue
        raise DiscoveryError('No se encontró la partida en Ryujinx. Continúa la partida y comprueba que el juego '
                             'sea la versión 1.3.0.')

    def read(self, address: int, length: int) -> bytes:
        if not 0 < address < self.LIMIT - length:
            raise ValueError('Los datos del juego no están disponibles.')
        return self.process.read(self.base + address, length)

    def _pointer(self, address: int) -> int:
        return struct.unpack('<Q', self.read(address, 8))[0]

    def _expect(self, address: int, name: str) -> int:
        label = name.encode() + b'\0'
        if self.read(self._pointer(self._pointer(address) + 0x10), len(label)) != label:
            raise ValueError('Los datos del juego no están disponibles.')
        return address

    def _array(self, address: int, name: str, count: int) -> list[int]:
        self._expect(address, name + '[]')
        if self._pointer(address + 0x18) != count:
            raise ValueError('Los datos del juego no están disponibles.')
        return list(struct.unpack(f'<{count}Q', self.read(address + 0x20, 8 * count)))

    def _save(self) -> int:
        statics = self._pointer(self._pointer(self.MAIN + self.game.save_pointer) + 0xB8)
        return self._expect(self._pointer(statics + 0x10), 'PlayerWork')

    def party(self) -> Box:
        if not self.process.alive():
            raise DiscoveryError('El emulador se cerró.')
        holder = self._expect(self._pointer(self._save() + self.PARTY_FIELD), 'PokeParty')
        party: Box = []
        for slot, member in enumerate(self._array(self._pointer(holder + 0x10), 'PokemonParam', 6), 1):
            stored, calculated = self._pointer(member + 0x10), self._pointer(member + 0x18)
            raw = self.twice(stored + 0x20, NX_STORED) + self.twice(calculated + 0x20, NX_PARTY - NX_STORED)
            party.append(self._decode_member(raw, slot))
        members = [p for p in party if p]
        if not members:
            raise ValueError('Equipo no disponible.')
        saved = {p['encryption_constant']: self._known_moves(p) for p in members}
        party = self._with_battle_hp(members + [None] * (6 - len(members)), *self._battle_records())
        self.battle = self._sides(saved) if self._going else None
        return party

    # The moves hang from the battle object of each Pokémon, in a list of four. Which
    # field leads to it is worked out once per connection, from the player's own moves.
    SEARCH_SECONDS = 5.0
    FIELDS = range(0x10, 0x100, 8)
    ELEMENT = 0x20  # bytes kept of each element of the list
    _path: tuple[tuple[int, ...], int | None, Layout] | None = None
    _next_path_search = 0.0

    def _class_name(self, address: int) -> str:
        try:
            raw = self.read(self._pointer(self._pointer(address) + 0x10), 48)
        except (DiscoveryError, ValueError):
            return ''
        name = raw.split(b'\0')[0]
        return name.decode('ascii', 'ignore') if len(name) > 2 and name.isascii() and name.decode('ascii').isprintable() else ''

    def _children(self, address: int) -> list[tuple[int, int, str]]:
        """(field, object, class name) of every object an object points to."""
        try:
            fields = struct.unpack(f'<{len(self.FIELDS)}Q', self.read(address + self.FIELDS.start, 8 * len(self.FIELDS)))
        except (DiscoveryError, ValueError):
            return []
        return [(field, value, name) for field, value in zip(self.FIELDS, fields)
                if value and value % 8 == 0 and (name := self._class_name(value))]

    def _four(self, array: int, inner: int | None) -> bytes:
        """The four elements side by side; ``inner`` is the field that leads to the move itself."""
        if self._pointer(array + 0x18) != 4:
            raise ValueError('No es una lista de cuatro movimientos.')
        content = b''
        for element in struct.unpack('<4Q', self.read(array + 0x20, 32)):
            if element and inner is not None:
                element = self._pointer(element + inner)
            content += self.read(element + 0x10, self.ELEMENT) if element else bytes(self.ELEMENT)
        return content

    def _moves_of(self, fighter: int) -> Slots | None:
        assert self._path is not None
        fields, inner, layout = self._path
        try:
            for field in fields:
                fighter = self._pointer(fighter + field)
            return read_slots(self._four(fighter, inner), layout)
        except (DiscoveryError, ValueError):
            return None

    def _find_path(self, mine: list[tuple[int, list[tuple[int, int]]]]) -> None:
        if not mine or time.monotonic() < self._next_path_search:
            return
        self._next_path_search = time.monotonic() + self.SEARCH_SECONDS
        fighter, moves = max(mine, key=lambda row: len(row[1]))
        names: set[str] = set()
        near = [((field,), child, name) for field, child, name in self._children(fighter)]
        far = [((*path, field), child, name) for path, parent, _ in near for field, child, name in self._children(parent)]
        for path, child, name in near + far:
            names.add(name)
            if not name.endswith('[]'):
                continue
            try:
                first = self._pointer(child + 0x20)
                for inner in (None, *(field for field, _, _ in self._children(first) if field < 0x40)):
                    layout = find_layout([(self._four(child, inner), moves)], range(self.ELEMENT, self.ELEMENT + 1))
                    if layout is None:
                        continue
                    self._path = path, inner, layout
                    if all([move for move, _, _ in self._moves_of(other) or ()] == [move for move, _ in known] for other, known in mine):
                        self.battle_note = {'moves_found': True, 'path': [*path, inner, *layout]}
                        return
                    self._path = None
            except (DiscoveryError, ValueError):
                continue
        self.battle_note = {'moves_found': False, 'classes': sorted(names)[:40]}

    def _sides(self, saved: dict[int, list[tuple[int, int]]]) -> dict[str, Any] | None:
        records, mine = [], []
        for index, fighter, source in self._fighters:
            try:
                raw = b''.join(self.read(self._pointer(source + field) + 0x20, size)
                               for field, size in ((0x10, NX_STORED), (0x18, NX_PARTY - NX_STORED)))
                member = decode_pk8(raw, 1, self.game.max_species)
                shown = struct.unpack('<4H', self.read(self._pointer(fighter + 0x10) + 0x20, 8))
            except (DiscoveryError, ValueError):
                continue
            if member is None:
                continue
            records.append((index, fighter, member, shown))
            if index < 6 and member['encryption_constant'] in saved:
                mine.append((fighter, saved[member['encryption_constant']]))
        if self._path is None:
            self._find_path(mine)
        if self._path is None:
            return None
        found = []
        for index, fighter, member, (species, _, maximum, hp) in records:
            slots = self._moves_of(fighter)
            if slots is None:
                continue
            found.append(_switch_record((index, member['encryption_constant']), species, member['form'], member['level'], hp, maximum, slots))
        return self._switch_sides(found)

    def _battle_records(self) -> tuple[Battle, dict[int, tuple[int, int]]]:
        everyone, health = [], {}
        self._fighters: list[tuple[int, int, int]] = []
        try:
            if not self.game.battle_pointer:
                return (), {}
            statics = self._pointer(self._pointer(self.MAIN + self.game.battle_pointer) + 0xB8)
            process = self._expect(self._pointer(statics), 'BattleProc')
            module = self._expect(self._pointer(process + 0x20), 'MainModule')
            # This side follows the screen; the one at +0x110 has already resolved the turn.
            side = self._expect(self._pointer(module + 0x108), 'BattleEnv')
            group = self._expect(self._pointer(side + 0x10), 'POKECON')
            for index, address in enumerate(self._array(self._pointer(group + 0x20), 'BTL_POKEPARAM', 30)):
                if not address:
                    continue
                core = self._pointer(address + 0x10)
                species, _, maximum, hp = struct.unpack('<4H', self.read(core + 0x20, 8))
                if not species:
                    continue
                source = self._pointer(core + 0x10)
                stored = self._pointer(source + 0x10)
                identity = struct.unpack('<I', self.read(stored + 0x20, 4))[0]
                everyone.append((address, identity))
                self._fighters.append((index, address, source))
                if index < 6 and 0 < maximum <= 999 and hp <= maximum:
                    health[identity] = (hp, maximum)
        except (DiscoveryError, ValueError):
            return (), {}  # Not in battle, or it is starting or ending.
        return tuple(everyone), health

    def _decode_member(self, raw: bytes, slot: int) -> dict[str, Any] | None:
        return decode_pk8(raw, slot, self.game.max_species)

    def box(self, number: int) -> tuple[Box, int]:
        if type(number) is not int or not 1 <= number <= self.game.boxes:
            raise ValueError(f'Número de caja inválido: usa 1 a {self.game.boxes}.')
        trays = self._array(self._pointer(self._save() + self.BOXES_FIELD), 'SaveBoxTrayData', self.game.boxes)
        members: Box = []
        damaged = 0
        for slot, address in enumerate(self._array(trays[number - 1], 'SerializedPokemonFull', SLOTS), 1):
            try:
                members.append(decode_pk8(self.twice(address + 0x20, NX_PARTY), slot, self.game.max_species, party=False))
            except InvalidPokemon:
                members.append(None)
                damaged += 1
        if damaged > MAX_DAMAGED:
            raise ValueError(f'La caja {number} no contiene datos válidos.')
        return members, damaged


def _switch_record(key: tuple[int, int], species: int, form: int, level: int, hp: int, maximum: int, slots: Slots) -> Record:
    # Types are the ones of the species: the place of a type changed in battle is not known.
    # Nor is the maximum PP certain: without it, only drops that are seen count as used moves.
    return {'key': key, 'identity': key[1], 'species_id': species, 'form': form, 'level': level, 'hp': hp, 'max_hp': maximum,
            'types': None, 'stages': {}, 'active': False, 'moves': [(move, pp, None) for move, pp, _ in slots]}


READERS: dict[str, type[GameReader]] = {'ds': DesmumeReader, 'switch': RyujinxReader}


def open_reader(name: str, pid: int | None = None, cancel: Cancel = None) -> GameReader:
    game = GAMES[name]
    process = WindowsProcess(pid, game.family)
    try:
        return (UnityReader if game.save_pointer else READERS[game.family])(game, process, cancel)  # type: ignore[call-arg]
    except BaseException:
        process.close()
        raise
