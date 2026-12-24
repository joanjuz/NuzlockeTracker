"""The current battle, as shown in the «Combate» tab: names and move data added to what was seen."""
from typing import Any

from ..battle_log import BattleLog
from ..rival_notes import RivalNotes


class BattleMixin:
    battle_log:BattleLog
    rival_notes:RivalNotes
    diagnostic:dict[str,Any]|None

    def observe_battle(self,sample:dict[str,Any]|None)->dict[str,Any]|None:
        """Record one reading and return what the state publishes; None before the first battle."""
        self.battle_log.update(sample)
        if sample is not None and isinstance(self.diagnostic,dict):
            # Enough to tell from a saved diagnostic whether the rival was found; no Pokémon data.
            self.diagnostic['battle_tab']={'rivals':len(sample['rival']),'rival_in_field':any(p['active'] for p in sample['rival'])}
        return self.battle_view()

    def battle_view(self)->dict[str,Any]|None:
        view=self.battle_log.view()
        if view is None:return None
        earlier=self.rival_notes.observe(view)
        for side in ('mine','rival','others'):
            for p in view[side]:self._name_combatant(p)
        for line in view['log']:
            line['species']=self.catalog.name('species',line.pop('species_id'))
            line['move']=self._battle_move(line['move'])
        view['earlier']=earlier and {'at':earlier['at'],'times':earlier['times'],'pokemon':[
            {**p,'species':self.catalog.name('species',p['species_id']),'moves':[self._battle_move(m) for m in p['moves']]} for p in earlier['pokemon']]}
        return view

    def _name_combatant(self,p:dict[str,Any])->None:
        p['species']=self.catalog.name('species',p['species_id'])
        if p['types'] is None:p['types']=self.reference.pokemon_types(p['species_id'],p['form'])
        p['moves']=[{**self._battle_move(m['id']),**m} for m in p['moves']]

    def _battle_move(self,number:int)->dict[str,Any]:
        try:known=self.reference.move(number,self.catalog)
        except ValueError:known={}
        return {'id':number,'name':known.get('name') or self.catalog.name('moves',number),
                **{key:known.get(key) for key in ('type','category','power','accuracy')}}
