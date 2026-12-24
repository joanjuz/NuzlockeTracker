"""Reference data, distinct from live PK7 values and randomizer metadata."""
import copy,json
from pathlib import Path
from .learnsets import learned, reference as reference_learnset
from .species_reference import SpeciesReference
from .multigen import reference as multigen
from .multigen.games import GAMES as MULTIGEN_GAMES
from .multigen.rom_data import SOURCE as ROM_SOURCE
DATA=Path(__file__).resolve().parent.parent/'data'
ROUTE_PROFILES={
    'Ultra Moon 1.0':('Routes_UltraMoon.json','ultra-moon-1.0'),
    'Ultra Sun 1.0':('Routes_UltraMoon.json','ultra-sun-1.0'),
    'Pokémon X 1.0':('Routes_XY.json','pokemon-x-1.0'),
    'Pokémon Y 1.0':('Routes_XY.json','pokemon-y-1.0'),
    'Omega Ruby 1.0':('Routes_ORAS.json','omega-ruby-1.0'),
    'Alpha Sapphire 1.0':('Routes_ORAS.json','alpha-sapphire-1.0'),
}
class ReferenceData:
    def __init__(self):
        self.analysis=json.loads((DATA/'Analysis_USUM.json').read_text(encoding='utf-8'))
        self.moves=json.loads((DATA/'MoveDetails_USUM.json').read_text(encoding='utf-8'))['moves']
        self.species_reference=SpeciesReference()
    template_moves = None
    game_data = None
    rom_data = None
    game_provider = None
    def mega_preview(self,p,catalog,game):
        """Informational projection for a matching held stone, never actual battle stats."""
        if p.get('form',0)!=0:return None
        stone=self.species_reference.mega_stone(p.get('item_id'))
        if stone is None or stone['species']!=p.get('species_id'):return None
        reference=self.species_reference.lookup(stone['species'],stone['form'],game)
        if reference is None:return None
        source=reference['source'];stats=reference['base_stats'];types=reference['types'];abilities=reference['abilities']
        imported=self.game_data.species(stone['species'],stone['form'],game) if self.game_data is not None else None
        if imported is not None:
            from .game_data import TYPE_NAMES,STAT_KEYS,SOURCE
            source=SOURCE
            stats={label:imported['baseStats'][key] for key,label in STAT_KEYS.items()}
            types=list(dict.fromkeys(TYPE_NAMES[index] for index in imported['types']))
            abilities=imported['abilities']
            normal=self.game_data.species(stone['species'],0,game)
            slots=[i for i,value in enumerate(normal['abilities']) if value==p.get('ability_id') and value>0] if normal else []
            if slots:abilities=[imported['abilities'][i] for i in slots]
        choices=set(value for value in abilities if value>0)
        ability_id=next(iter(choices)) if len(choices)==1 else 0
        ability=((self.game_data.ability_name(ability_id,game) if self.game_data is not None else None) or catalog.name('abilities',ability_id)) if ability_id else 'Habilidad por confirmar'
        return {'form':stone['form'],'label':stone['label'],'base_stats':stats,'base_stats_source':source,
                'types':types,'ability_id':ability_id,'ability':ability,'ability_known':bool(ability_id),'sprite_id':stone['sprite_id'],
                'item_id':p['item_id'],'source':'Simulación mega · '+source,'reference_only':imported is None}
    def move(self,id,catalog):
        result=copy.deepcopy(self.moves.get(str(id)))
        if result is None:result=multigen.move(id)
        if result is None:raise ValueError('Movimiento fuera del catálogo USUM.')
        custom=catalog.metadata('moves',id)
        if custom:
            result.update(custom);result['source']='Catálogo ROM · '+catalog.custom['label'];result['rom_override']=True
        else:result['rom_override']=False
        template=(self.template_moves or {}).get(str(id))
        if template:
            result.update(copy.deepcopy(template))
            result['source']='Plantilla pk3DS Progressive (datos importados)'
            result['rom_override']=True
        if self.game_data is not None and self.game_provider is not None:
            imported=self.game_data.move(id,self.game_provider())
            if imported is not None:result.update(imported)
        if self.rom_data is not None and self.game_provider is not None:
            result.update(self.rom_data.move(id,self.game_provider()) or {})
        return result
    def learnset(self,species,form,level,game,catalog,local=True):
        """Moves a Pokémon may already have learned by level. ``local`` allows the data of the player's own ROM."""
        own=self.rom_data.learnset(species,form,game) if local and self.rom_data is not None else None
        found=(own,ROM_SOURCE) if own else reference_learnset(species,form,game)
        moves=[]
        for ident,at in learned(found[0],level) if found else ():
            try:known=self.move(ident,catalog)
            except ValueError:known={}
            moves.append({'id':ident,'level':at,'name':known.get('name') or catalog.name('moves',ident),
                          'type':known.get('type'),'category':known.get('category')})
        return {'species_id':species,'form':form,'level':level,'game':game,'source':found[1] if found else None,'from_rom':bool(own),'moves':moves}
    def wild(self,game,catalog):
        """Route catalog plus the wild Pokémon read from the player's ROM, when there are any."""
        result=self.routes(game)
        found=self.rom_data.encounters(game) if self.rom_data is not None else {}
        for route in result['routes'] if found else ():
            methods={}
            for ident in route.get('ids') or [route['id']]:
                for method,rows in found.get(str(ident),()):
                    known=methods.setdefault(method,{})
                    for species,form,low,high in rows:
                        old=known.get((species,form),(low,high))
                        known[species,form]=(min(old[0],low),max(old[1],high))
            if methods:
                route['wild']=[{'method':method,'pokemon':[{'species_id':species,'form':form,'name':catalog.name('species',species),'min':low,'max':high}
                                for (species,form),(low,high) in rows.items()]} for method,rows in methods.items()]
        return result
    def routes(self,game):
        if game in MULTIGEN_GAMES:return multigen.routes(MULTIGEN_GAMES[game])
        if game not in ROUTE_PROFILES:return {'schema_version':1,'game':game,'routes':[]}
        filename,game_key=ROUTE_PROFILES[game]
        result=json.loads((DATA/filename).read_text(encoding='utf-8'))
        result['game']=game
        result['game_key']=game_key
        return result

    def types_label(self):
        game=self.game_provider() if self.game_provider is not None else None
        if self.rom_data is not None and self.rom_data.active(game):return ROM_SOURCE
        return 'Referencia '+multigen.LABELS[multigen.TABLES[game]] if game in MULTIGEN_GAMES else 'Referencia USUM'

    def pokemon_types(self,species,form):
        if self.game_data is not None and self.game_provider is not None:
            from .game_data import TYPE_NAMES
            row=self.game_data.species(species,form,self.game_provider())
            if row is not None:return list(dict.fromkeys(TYPE_NAMES[i] for i in row['types']))
        game=self.game_provider() if self.game_provider is not None else None
        rom=self.rom_data.species(species,form,game) if self.rom_data is not None else None
        if rom is not None:return rom['types']
        if game in MULTIGEN_GAMES:
            # Exact generation: before Gen6 there is no Fairy type.
            known=self.species_reference.lookup(species,form,game) or self.species_reference.lookup(species,0,game)
            if known is not None:return known['types']
        return self.analysis['pokemon'].get(f'{species}:{form}',self.analysis['pokemon'].get(f'{species}:0',[]))
