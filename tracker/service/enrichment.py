"""Names, types, stats and evolutions added to each decoded Pokémon, and the data the player imports."""
import copy

from ..game_data import SOURCE as GAME_DATA_SOURCE, STAT_KEYS, TYPE_NAMES
from ..locations import location_name
from ..multigen.rom_data import SOURCE as ROM_SOURCE


class EnrichmentMixin:
    def refresh_template(self,p):
        if not isinstance(p,dict):return p
        data=dict(p)
        species=p.get('species_id')
        game=self.state['game']
        imported=self.game_data.species(species,p.get('form',0),game)
        data.pop('game_data_source',None)
        data.pop('species_abilities',None)
        # CSV rows identify species, not forms. A regional/mega form must not
        # inherit the normal species' imported bases without form evidence.
        template=self.templates.data['stats'].get(str(species)) if p.get('form',0)==0 else None
        fallback=self.reference.species_reference.lookup(species,p.get('form',0),game)
        data['base_stats_source']='pk3DS Progressive' if template is not None else fallback['source'] if fallback else 'No disponible'
        data['base_stats']=template if template is not None else fallback['base_stats'] if fallback else None
        if type(species) is int:
            data['types']=self.catalog.metadata('species',species).get('types',self.reference.pokemon_types(species,p.get('form',0)))
            data['type_source']='Catálogo ROM' if self.catalog.metadata('species',species).get('types') else self.reference.types_label()
            data['species']=self.catalog.name('species',species)
        if 'ability_id' in p:data['ability']=self.catalog.name('abilities',p['ability_id'])
        rom=self.rom_data.species(species,p.get('form',0),game)
        if rom is not None:
            data['base_stats']=rom['base_stats']
            data['base_stats_source']=ROM_SOURCE
            data['species_abilities']=[{'id':i,'name':self.catalog.name('abilities',i)} for i in dict.fromkeys(rom['abilities']) if i]
        if imported is not None:
            data['types']=list(dict.fromkeys(TYPE_NAMES[i] for i in imported['types']))
            data['type_source']=GAME_DATA_SOURCE
            data['species']=imported['name']
            data['base_stats']={label:imported['baseStats'][key] for key,label in STAT_KEYS.items()}
            data['base_stats_source']=GAME_DATA_SOURCE
            data['species_abilities']=[{'id':i,'name':self.game_data.ability_name(i,game) or self.catalog.name('abilities',i)} for i in imported['abilities']]
            data['game_data_source']=GAME_DATA_SOURCE
        if 'ability_id' in p:
            data['ability']=self.game_data.ability_name(p['ability_id'],game) or data['ability']
        evolutions=[]
        imported_evolutions=self.game_data.evolutions(species,p.get('form',0),game,self.catalog)
        for evo in imported_evolutions if imported_evolutions is not None else self.templates.evolutions(species,p.get('form',0)):
            target=evo['target']
            result_form=evo.get('target_form',0)
            target_record=self.game_data.species(target,result_form,game)
            name=target_record['name'] if target_record is not None else self.catalog.name('species',target)
            if target_record is None and result_form==1 and target in (20,26,28,38,51,53,75,76,89,103,105):
                name+=' de Alola'
            # PokeAPI maintains regional forms under distinct Pokémon IDs.
            regional_sprites={20:10092,26:10100,28:10102,38:10104,51:10106,53:10108,75:10110,76:10111,89:10113,103:10114,105:10115}
            evo_data={**evo,'target_name':name,'sprite_id':regional_sprites.get(target,target) if result_form==1 else target}
            evolutions.append(evo_data)
        data['evolutions']=evolutions
        data['mega_preview']=self.reference.mega_preview(data,self.catalog,game)
        moves=p.get('moves')
        if isinstance(moves,list) and len(moves)==4:
            data['analysis_moves']=[self.reference.move(i,self.catalog) if i else None for i in moves]
            data['move_names']=[(self.game_data.move(i,game) or {}).get('name',self.catalog.name('moves',i)) if i else '—' for i in moves]
        return data

    def enrich(self,p):
        if p is None:return None
        p=dict(p);p['types']=self.catalog.metadata('species',p['species_id']).get('types',self.reference.pokemon_types(p['species_id'],p.get('form',0)))
        p['type_source']='Catálogo ROM' if self.catalog.metadata('species',p['species_id']).get('types') else self.reference.types_label()
        p['analysis_moves']=[self.reference.move(m,self.catalog) if m else None for m in p['moves']]
        p['species']=self.catalog.name('species',p['species_id'])
        p['ability']=self.catalog.name('abilities',p['ability_id']);p['item']=self.catalog.name('items',p['item_id'])
        p['met_location']=location_name(p.get('met_location_id',0),p.get('origin_version',33))
        p['egg_location']=location_name(p.get('egg_location_id',0),p.get('origin_version',33))
        p['move_names']=[self.catalog.name('moves',m) if m else '—' for m in p['moves']]
        return self.refresh_template(p)

    def preview_game_data(self,content,game):
        with self.condition:
            def compare(doc):
                differences=[]
                for row in doc['species']:
                    if len(differences)>=8:break
                    current=self.refresh_template({'species_id':row['speciesId'],'form':row['formId']})
                    after=list(dict.fromkeys(TYPE_NAMES[i] for i in row['types']))
                    if current.get('types')!=after:
                        differences.append({'record':f"Pokémon {row['speciesId']} · forma {row['formId']}",'field':'Tipos','before':current.get('types'),'after':after})
                    stats={label:row['baseStats'][key] for key,label in STAT_KEYS.items()}
                    if current.get('base_stats')!=stats:
                        differences.append({'record':f"Pokémon {row['speciesId']} · forma {row['formId']}",'field':'Estadísticas base','before':current.get('base_stats') or 'Sin estadísticas base importadas','after':stats})
                for row in doc['moves']:
                    if len(differences)>=14:break
                    if row['id']==0:continue
                    old=self.reference.move(row['id'],self.catalog)
                    after={k:row[k] for k in ('power','accuracy','pp','priority')}
                    after.update(type=TYPE_NAMES[row['typeId']],category=['Estado','Físico','Especial'][row['category']])
                    before={k:old.get(k) for k in after}
                    if before!=after:differences.append({'record':f"Movimiento {row['id']}",'field':'Propiedades','before':before,'after':after})
                for row in doc['evolutions']:
                    if len(differences)>=20:break
                    current=self.refresh_template({'species_id':row['speciesId'],'form':row['formId']})
                    before=[r['target'] for r in current['evolutions']]
                    differences.append({'record':f"Pokémon {row['speciesId']} · forma {row['formId']}",'field':'Rutas de evolución (incluye métodos y niveles del JSON)','before':before,'after':copy.deepcopy(row['routes'])})
                return differences
            return self.game_data.preview(content,game,compare)

    def _refresh_game_data(self):
        state=self.snapshot()
        self.update(party=[self.refresh_template(p) for p in state['party']],
                    boxes={k:[self.refresh_template(p) for p in members] for k,members in state['boxes'].items()},
                    game_data=self.game_data.status(state['game']),rom_data={'active':self.rom_data.active(state['game'])})

    def apply_game_data(self,preview_token,game,acknowledge_unknown=False):
        with self.condition:
            self.game_data.apply(preview_token,game,acknowledge_unknown)
            self._refresh_game_data()
            return self.game_data.status(self.state['game'])

    def remove_game_data(self):
        with self.condition:
            self.game_data.remove(self.state['game'])
            self._refresh_game_data()
            return self.game_data.status(self.state['game'])

    def load_rom_data(self,game,code,file,parts):
        with self.condition:
            self.rom_data.load(game,code,file,parts)
            self._refresh_game_data()

    def remove_rom_data(self):
        with self.condition:
            self.rom_data.remove()
            self._refresh_game_data()

    def import_templates(self, files):
        result=self.templates.import_csv(files)
        self.reference.template_moves=self.templates.data['moves']
        state=self.snapshot()
        party=[self.refresh_template(p) for p in state['party']]
        boxes={k:[self.refresh_template(p) for p in members] for k,members in state['boxes'].items()}
        self.update(party=party,boxes=boxes,templates=result)
        return result
