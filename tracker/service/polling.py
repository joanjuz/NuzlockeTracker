"""One read-only memory reading per worker tick, and the DS and Switch reader."""
import time
from collections.abc import Callable
from typing import Any

from ..pokemon import decode_party
from ..profiles import capture_party

# Six decoded party slots (None = empty slot), as produced by decode_party().
Party=list[dict[str,Any]|None]


class PollingMixin:
    # ------------------------------------------------------------------
    # Memory polling. poll() runs once per worker tick: read the party,
    # merge battle HP, advance at most one PC box and publish one update().
    # Every access goes through self.reader.read(); nothing is ever written.
    # ------------------------------------------------------------------
    def poll(self) -> None:
        if self.profile.family!='3ds':
            self._poll_multigen();return
        party=self._read_party()
        if self.profile.generation==6:
            self._poll_gen6(party)
        else:
            self._poll_gen7(party)

    def _cancel_predicate(self,generation:int)->Callable[[],bool]:
        """Cancel PC work when the connection changes or the worker stops."""
        return lambda:generation!=self.connection_generation or self.stop.is_set()

    def _read_party(self)->Party|None:
        """Decode and enrich the overworld team.

        Gen6 overworld party may be temporarily unavailable or stale while
        the game is in battle (the battle roster is verified separately), so
        an invalid Gen6 snapshot yields None. Gen7 errors propagate.
        """
        try:
            return [self.enrich(p) for p in decode_party(capture_party(self.reader,self.profile),
                    max_species=721 if self.profile.generation==6 else 807)]
        except ValueError:
            if self.profile.generation!=6:raise
            return None

    # -- DS and Switch (tracker.multigen) ------------------------------
    MULTIGEN_BOX_SECONDS=10.0

    # Changing maps leaves the data unreadable for one or two seconds.
    MULTIGEN_GRACE_SECONDS=4.0

    def _multigen_message(self)->str:
        return (f'{self.profile.emulator} · equipo y {self.profile.box_count} cajas'
                +('' if self.profile.verified else ' · juego sin validar todavía'))

    def _poll_multigen(self)->None:
        reader=self.reader
        try:self._read_multigen()
        except ValueError:
            # Keep the last reading through a short gap; a longer one is reported.
            last=getattr(reader,'last_good',None)
            if last is None or time.monotonic()-last>self.MULTIGEN_GRACE_SECONDS:raise
        else:reader.last_good=time.monotonic()

    def _read_multigen(self)->None:
        """The reader validates every Pokémon; boxes are small enough for one pass."""
        party=self.reader.party()
        if self.diagnostic is not None and getattr(self.reader,'battle_note',None):self.diagnostic['battle_moves']=self.reader.battle_note
        changes:dict[str,Any]={'party':[self.enrich(p) for p in party],'stale':False,'battle_hp':self.reader.in_battle,
            'battle':self.observe_battle(getattr(self.reader,'battle',None)),
            'connection':{'status':'connected','message':self._multigen_message()}}
        if self.scan_next is not None:
            total=self.profile.box_count
            boxes={str(n):[self.enrich(p) for p in self.reader.box(n)[0]] for n in range(1,total+1)}
            self.scan_next=None;self.scan_verified=set(range(1,total+1))
            self.next_box_refresh_at=time.monotonic()+self.MULTIGEN_BOX_SECONDS
            changes.update(boxes=boxes,box_verified=True,box_status='verified',scan={'active':False,'completed':total})
        self.update(live_party=True,**changes)
