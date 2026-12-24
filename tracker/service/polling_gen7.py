"""Reading of Ultra Sun and Ultra Moon: team, battle HP and the 32 boxes."""
import time
from dataclasses import replace
from typing import Any

from ..battle import apply_battle_hp
from ..battle_3ds import read_3ds_battle
from ..boxes import decode_box, read_box
from ..gen7_pc import Gen7BoxProbe
from ..process_memory import DiscoveryCancelled
from ..profiles import ULTRA_MOON_10, GameProfile

# Six decoded party slots (None = empty slot), as produced by decode_party().
Party=list[dict[str,Any]|None]


class Gen7PollingMixin:
    # -- Gen7 USUM -----------------------------------------------------
    def _poll_gen7(self,party:Party)->None:
        party,in_battle=apply_battle_hp(self.reader,party,self.profile.name)
        saved=self.snapshot_fields('box_verified','selected_box','box_status')
        changes:dict[str,Any]={'party':party,'stale':False,'battle_hp':in_battle,
            'battle':self.observe_battle(read_3ds_battle(self.reader,party,self.profile.name) if in_battle else None)}
        if self.scan_next is not None:
            changes.update(self._gen7_scan_step())
        elif saved.get('box_verified') and self.sun_box_base is not None:
            changes.update(self._gen7_refresh_selected_box(saved))
        status=changes.get('box_status',saved.get('box_status','pending'))
        changes['connection']=self._gen7_connection(status)
        if self.diagnostic is not None:
            self.diagnostic.update(box_address=hex(self.profile.box_address),box_status=status,
                box_verified=changes.get('box_verified',saved.get('box_verified',False)),battle_hp=in_battle)
        self.update(live_party=True,**changes)

    @staticmethod
    def gen7_box_candidates(profile:GameProfile)->tuple[int,...]:
        """USUM PC bases to probe: profile base, Moon base and Moon base shifted like the party."""
        delta=profile.party_address-ULTRA_MOON_10.party_address
        return tuple(a for a in (profile.box_address,ULTRA_MOON_10.box_address,
                     ULTRA_MOON_10.box_address+delta) if 0x30000000<=a<=0x40000000-32*6960)

    def _gen7_scan_step(self)->dict[str,Any]:
        """Read the next of the 32 USUM boxes; finish the scan after box 32."""
        number=self.scan_next
        if self.gen7_probe is None:
            self.gen7_probe=Gen7BoxProbe(self.gen7_box_candidates(self.profile),
                cancel=self._cancel_predicate(self.connection_generation))
        self.gen7_probe.read(self.reader,number)
        done=number==32
        self.scan_next=None if done else number+1
        changes:dict[str,Any]={'box_verified':False,'box_status':'pending',
                               'scan':{'active':not done,'completed':number}}
        if done:
            changes.update(self._gen7_finish_scan())
        return changes

    def _gen7_finish_scan(self)->dict[str,Any]:
        """Publish the 32 boxes only for a unique populated PC candidate."""
        chosen,boxes=self.gen7_probe.finish()
        changes:dict[str,Any]={'box_status':self.gen7_probe.status}
        if self.diagnostic is not None:
            self.diagnostic['gen7_box_candidates']=self.gen7_probe.diagnostic()
        if chosen is not None:
            changes['boxes']={k:[self.enrich(p) for p in box] for k,box in boxes.items()}
            changes['box_verified']=True
            self.scan_verified=set(range(1,33))
            self.sun_box_base=chosen
            self.profile=replace(self.profile,box_address=chosen)
        else:self.scan_verified=set()
        self.gen7_probe=None
        self.next_box_refresh_at=time.monotonic()+180.0
        return changes

    def _gen7_refresh_selected_box(self,saved:dict[str,Any])->dict[str,Any]:
        """Re-read only the selected box once the whole PC layout was verified."""
        number=saved['selected_box']
        try:
            raw=read_box(self.reader,number,self.sun_box_base)
            if raw!=read_box(self.reader,number,self.sun_box_base):
                raise ValueError('La caja cambió entre lecturas')
            members=decode_box(raw)
            # Shallow copy: only this box gets a fresh list; the other
            # box lists are never mutated in place.
            with self.condition:boxes=dict(self.state.get('boxes') or {})
            boxes[str(number)]=[self.enrich(p) for p in members]
            return {'boxes':boxes}
        except DiscoveryCancelled:raise
        except (ValueError,ConnectionError,OSError):
            self.scan_next=1;self.gen7_probe=None
            return {'box_verified':False,'box_status':'invalid',
                    'scan':{'active':True,'completed':0}}

    _GEN7_MESSAGES:dict[str,str]={
        'verified':'equipo y 32 cajas verificadas',
        'pending':'equipo conectado; verificando cajas',
        'pending_empty':'equipo conectado; cajas pendientes (deposita un Pokémon)',
        'ambiguous':'equipo conectado; varias copias de PC, cajas pendientes',
        'invalid':'equipo conectado; cajas pendientes de una lectura válida'}

    @classmethod
    def _gen7_connection(cls,status:str)->dict[str,str]:
        return {'status':'connected','message':'Conectado · '+cls._GEN7_MESSAGES.get(status,cls._GEN7_MESSAGES['pending'])}
