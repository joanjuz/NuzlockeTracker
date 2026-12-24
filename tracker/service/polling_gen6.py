"""Reading of X/Y and ORAS: team, battle HP and the 31 boxes."""
import time
from dataclasses import replace
from typing import Any

from ..battle_3ds import read_3ds_battle
from ..battle_gen6 import apply_gen6_battle_hp
from ..gen6_memory_scan import search_pc_memory
from ..gen6_pc import Gen6BoxProbe
from ..level_caps_auto import party_levels
from ..process_memory import DiscoveryCancelled
from ..profiles import PROFILES

# Six decoded party slots (None = empty slot), as produced by decode_party().
Party=list[dict[str,Any]|None]


class Gen6PollingMixin:
    # Where the last battle HP was confirmed ('stats'); the rivals' records follow.
    gen6_located:dict[str,int]

    # -- Gen6 X/Y/ORAS -------------------------------------------------
    def _poll_gen6(self,party:Party|None)->None:
        saved=self.snapshot_fields('party','stale','box_verified')
        # Battle HP may be applied to a cached party when the overworld read fails.
        # Cached levels cannot serve as a fresh confirmation of a level increase.
        fresh_levels=party_levels(party)
        self.gen6_located={}
        party,gen6_battle=self._gen6_battle_party(party,saved)
        # Keep memory snapshots isolated and reject apparently valid but
        # inconsistent RAM instead of guessing a PC base from empty bytes.
        changes:dict[str,Any]={'party':party,'stale':False,'battle_hp':gen6_battle,
            'battle':self.observe_battle(read_3ds_battle(self.reader,party,self.profile.name,self.gen6_located.get('stats')) if gen6_battle else None)}
        if self.scan_next is not None:
            changes.update(self._gen6_scan_step(saved))
        else:
            changes['connection']=self._gen6_idle_connection(saved)
        self.update(live_party=bool(fresh_levels) and fresh_levels==party_levels(party),**changes)
        if self.diagnostic is not None:
            self.diagnostic.update(box_status=('verified' if self.snapshot_fields('box_verified').get('box_verified') else 'unverified_gen6'),
                box_address=hex(self.profile.box_address),validated_team_slots=sum(p is not None for p in party),
                battle_hp=gen6_battle)

    def _gen6_battle_party(self,party:Party|None,saved:dict[str,Any])->tuple[Party,bool]:
        """Merge verified Gen6 battle HP; raise ValueError if no team is usable."""
        if not party or not any(party):
            previous=saved.get('party',[]) if not saved.get('stale',True) else []
            if not previous or not any(previous):
                raise ValueError('Equipo PK6 temporalmente no disponible.')
            party,gen6_battle=apply_gen6_battle_hp(
                self.reader,previous,self.profile.name,self.profile.party_address,self.diagnostic,self.gen6_located)
            if not gen6_battle:
                raise ValueError('Equipo PK6 temporalmente no disponible; esperando regreso.')
            return party,gen6_battle
        party,gen6_battle=apply_gen6_battle_hp(
            self.reader,party,self.profile.name,self.profile.party_address,self.diagnostic,self.gen6_located)
        # If the overworld mirror changes during combat, compare
        # against last verified team. Never trust a stored party alone:
        # the complete runtime battle roster/HP must validate as well.
        if not gen6_battle and not saved.get('stale',True) and any(saved.get('party',[])):
            previous,in_battle=apply_gen6_battle_hp(
                self.reader,saved['party'],self.profile.name,self.profile.party_address,None,self.gen6_located)
            if in_battle:party,gen6_battle=previous,True
        return party,gen6_battle

    def _gen6_scan_step(self,saved:dict[str,Any])->dict[str,Any]:
        """Read the next of the 31 Gen6 boxes; finish the scan after box 31."""
        number=self.scan_next
        if self.gen6_probe is None:
            original=PROFILES[self.profile.name].party_address
            shift=self.profile.party_address-original
            generation=(self.config or {}).get('_connection_generation',self.connection_generation)
            self.gen6_probe=Gen6BoxProbe(self.profile.box_address,shift,
                cancel=self._cancel_predicate(generation))
            if self.diagnostic is not None:
                self.diagnostic['gen6_party_shift']=shift
        self.gen6_probe.read(self.reader,number)
        done=number==31
        self.scan_next=None if done else number+1
        changes:dict[str,Any]={'scan':{'active':not done,'completed':number}}
        if done:
            changes.update(self._gen6_finish_scan(saved))
        return changes

    def _gen6_finish_scan(self,saved:dict[str,Any])->dict[str,Any]:
        """Publish the 31 boxes only for a unique validated PC base."""
        chosen,verified_boxes=self.gen6_probe.finish()
        if self.diagnostic is not None:
            self.diagnostic['gen6_box_candidates']=self.gen6_probe.diagnostic()
        if chosen is None and not self.gen6_research_done:
            self.gen6_research_done=True
            found,discovered=self._gen6_search_pc()
            if found is not None:
                chosen,verified_boxes=found,discovered
        changes:dict[str,Any]={}
        if chosen is not None:
            changes['boxes']={k:[self.enrich(p) for p in box]
                for k,box in verified_boxes.items()}
            changes['box_verified']=True
            self.scan_verified=set(range(1,32))
            self.profile=replace(self.profile,box_address=chosen)
        else:
            self.scan_verified=set()
            changes['box_verified']=bool(saved.get('box_verified',False))
        changes['connection']={'status':'connected','message':(
            'Gen6 experimental · equipo y 31 cajas PK6 verificadas · PS combate experimental'
            if chosen is not None else
            'Gen6 experimental · equipo válido; cajas no verificadas (prueba con Pokémon depositado)')}
        self.gen6_probe=None
        self.next_box_refresh_at=time.monotonic()+180.0
        return changes

    def _gen6_search_pc(self)->tuple[int|None,dict[str,list[dict[str,Any]|None]]|None]:
        """Bounded read-only PC search; cancellation propagates, other errors are reported."""
        try:
            generation=(self.config or {}).get('_connection_generation',self.connection_generation)
            found,discovered,search_report=search_pc_memory(
                self.reader,PROFILES[self.profile.name].box_address,
                cancel=self._cancel_predicate(generation))
            if self.diagnostic is not None:
                self.diagnostic['gen6_box_search']=search_report
            return found,discovered
        except DiscoveryCancelled:raise
        except (ValueError,ConnectionError,OSError) as exc:
            if self.diagnostic is not None:
                self.diagnostic['gen6_box_search']={
                    'error':str(exc)[:120]}
            return None,None

    @staticmethod
    def _gen6_idle_connection(saved:dict[str,Any])->dict[str,str]:
        return {'status':'connected','message':(
            'Gen6 experimental · equipo y cajas PK6 · PS combate experimental'
            if saved.get('box_verified') else
            'Gen6 experimental · equipo válido, cajas no verificadas')}
