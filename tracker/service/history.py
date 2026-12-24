"""Commands of the player about the run: deaths, origins and routes."""
from ..progress import ORIGIN_CATEGORIES, ORIGIN_KEY_PATTERN, pokemon_key


class HistoryMixin:
    def validate_mark_dead(self,cmd):
        key=cmd.get('key')
        if cmd.get('source','manual') not in ('manual','soullink-response'):
            raise ValueError('Origen de muerte inválido')
        if not isinstance(key,str) or len(key)>64:
            raise ValueError('Pokémon inválido para marcar muerte')
        state=self.snapshot()
        members=[*state.get('party',[]),*(p for box in state.get('boxes',{}).values() for p in box)]
        target=next((p for p in members if p and pokemon_key(p)==key and not p.get('egg') and p.get('checksum_valid') is True),None)
        if target is None:
            raise ValueError('No se encontró el Pokémon en tu equipo o cajas guardadas')
        if key in self.progress.data['deaths']:
            raise ValueError('Ese Pokémon ya está registrado en Muertos')
        return target

    def mark_dead(self,cmd):
        target=self.validate_mark_dead(cmd)
        if self.progress.mark_dead(target,source=cmd.get('source','manual')):
            self.update()

    def validate_revive(self,cmd):
        key=cmd.get('key')
        if not isinstance(key,str) or len(key)>64 or key not in self.progress.data['deaths'] and key not in self.progress.data['revived_pending']:
            raise ValueError('Pokémon no registrado en Muertos')

    def revive(self,cmd):
        self.validate_revive(cmd)
        if type(cmd.get('decrement_counter',False)) is not bool:
            raise ValueError('Opción de contador inválida')
        self.progress.revive(cmd['key'],cmd.get('decrement_counter',False))
        snapshot=self.snapshot()
        # A healed, current party member can be rearmed immediately.
        self.update(party=snapshot['party'],stale=snapshot['stale'])

    def validate_route_mark(self,cmd,undo=False):
        key=cmd.get('key')
        if not isinstance(key,str) or ORIGIN_KEY_PATTERN.fullmatch(key) is None:
            raise ValueError('Clave del Pokémon inválida')
        if undo:
            if key not in self.progress.data['route_marks']:
                raise ValueError('No existe una marca para quitar')
            return key, None
        kind=cmd.get('kind')
        if kind not in ('trade','fossil'):
            raise ValueError('Selecciona Fósil o Intercambiado')
        state=self.snapshot()
        roster=[*state.get('party',[]),
                *(p for box in state.get('boxes',{}).values() for p in box)]
        match=next((p for p in roster if isinstance(p,dict) and
                    p.get('checksum_valid') is True and pokemon_key(p)==key),None)
        if match is None:
            # The Pokémon may have left via trade AFTER the last valid scan.
            saved=self.progress.data['encounters'].get(key)
            if saved is None:
                raise ValueError('No hay ningún encuentro registrado con esa clave')
            match={**saved,'checksum_valid':True}
        return key, match

    def mark_route(self,cmd):
        key, pokemon=self.validate_route_mark(cmd)
        kind=cmd['kind']
        changed=self.progress.mark_route(pokemon,kind)
        if kind=='fossil':
            changed=self.progress.set_origin(pokemon,'fossil') or changed
        if changed:
            self.update()

    def clear_route_mark(self,cmd):
        key,_=self.validate_route_mark(cmd,undo=True)
        kind=self.progress.data['route_marks'][key]['kind']
        changed=self.progress.clear_route_mark(key)
        if kind=='fossil' and self.progress.data['origins'].get(key)=='fossil':
            member={**self.progress.data['encounters'].get(key,{})}
            if member and self.progress.set_origin(member,'auto'):
                changed=True
        if changed:
            self.update()

    def validate_set_origin(self,cmd):
        """Only annotate a known member; never allow arbitrary cache injection."""
        key=cmd.get('key')
        category=cmd.get('category')
        if not isinstance(key,str) or not 1<=len(key)<=64:
            raise ValueError('Identidad de Pokémon inválida')
        if category!='auto' and category not in ORIGIN_CATEGORIES:
            raise ValueError('Categoría de obtención inválida')
        state=self.snapshot()
        members=[*state.get('party',[]),
                 *(p for box in state.get('boxes',{}).values() for p in box),
                 *(entry.get('pokemon') for entry in (state.get('progress',{}).get('deaths',{}) or {}).values()
                   if isinstance(entry,dict))]
        target=next((p for p in members if isinstance(p,dict) and pokemon_key(p)==key
                     and p.get('checksum_valid') is True),None)
        if target is None:
            raise ValueError('Pokémon no encontrado en equipo, cajas o Muertos')
        return target

    def set_origin(self,cmd):
        target=self.validate_set_origin(cmd)
        key=pokemon_key(target)
        changed=self.progress.set_origin(target,cmd['category'])
        if cmd['category']!='fossil' and self.progress.data['route_marks'].get(key,{}).get('kind')=='fossil':
            changed=self.progress.clear_route_mark(key) or changed
        if changed:
            self.update()

    def validate_route_trade(self,cmd):
        ids={str(r['id']) for r in self.reference.routes(self.state['game'])['routes']}
        if cmd.get('route') not in ids or type(cmd.get('traded')) is not bool:
            raise ValueError('Ruta o estado Intercambiado inválido')

    def set_route_trade(self,cmd):
        self.validate_route_trade(cmd)
        if self.progress.set_traded_route(cmd['route'],cmd['traded']):
            self.update()

    def validate_route_miss(self,cmd):
        ids={str(r['id']) for r in self.reference.routes(self.state['game'])['routes']}
        if cmd.get('route') not in ids or type(cmd.get('missed')) is not bool:
            raise ValueError('Ruta o estado Miss inválido')

    def set_route_miss(self,cmd):
        self.validate_route_miss(cmd)
        self.progress.set_miss(cmd['route'],cmd['missed'])
        self.update()
