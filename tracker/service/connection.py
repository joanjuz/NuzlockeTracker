"""Choice of emulator process, connection and saved session."""
import json
import os
import time
from dataclasses import replace

from ..connectors import LimeGDB
from ..multigen.games import compatible
from ..multigen.readers import open_reader
from ..pokemon import decode_party
from ..process_memory import LimeProcessMemory, list_emulator_instances
from ..profiles import PROFILES, capture_party


class ConnectionMixin:
    @staticmethod
    def valid_connection(config):
        if not isinstance(config,dict) or config.get('game') not in PROFILES or config.get('mode') not in ('memory','gdb'):
            raise ValueError('Configuración de conexión no válida')
        pid=config.get('pid')
        port=config.get('port',24689)
        if pid is not None and (type(pid) is not int or not 1<=pid<=2**32-1):
            raise ValueError('PID inválido')
        if type(port) is not int or not 1<=port<=65535:
            raise ValueError('Puerto GDB inválido')
        result={'game':config['game'],'mode':config['mode'],'pid':pid,'port':port}
        identity=config.get('creation_id')
        if identity is not None:
            if not isinstance(identity,str) or not identity.isascii() or not identity.isdigit() or len(identity)>30:
                raise ValueError('Identidad de proceso inválida')
            result['creation_id']=identity
        return result

    def save_session(self):
        if not self.config:
            raise ValueError('Conecta primero un juego para guardar esta sesión')
        data={'schema_version':1,'connection':self.valid_connection(self.config)}
        self.session_path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.session_path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        os.replace(tmp,self.session_path)
        self.update(session_saved=True)

    def request_connection_change(self):
        with self.connection_lock:
            self.connection_generation+=1
            return self.connection_generation

    def close_reader(self):
        if self.reader:
            try:self.reader.close()
            except Exception:pass
        self.reader=None

    def validate_process(self,metadata):
        if not isinstance(metadata,dict):
            if self.config.get('creation_id'):
                raise ValueError('No se pudo verificar la identidad del emulador. Selecciona el proceso de nuevo.')
            return
        hint=metadata.get('game_hint')
        if hint and not compatible(self.config['game'],hint):
            raise ValueError('El proceso seleccionado corresponde a '+hint+'. Selecciona el juego o proceso correcto.')
        expected=self.config.get('creation_id')
        if expected and metadata.get('creation_id')!=expected:
            raise ValueError('El proceso del emulador cambió. Selecciona el proceso de nuevo.')

    def select_process(self,instances):
        """Choose the emulator for this attempt and leave it in self.config.

        A PID typed or picked by the user is strict until it connects once. A
        detected or restored PID is only a hint: it is reused while that very
        process lives and otherwise dropped, so restarting the emulator (or the
        tracker) never asks the user to clear it.
        """
        pid=self.config.get('pid');identity=self.config.get('creation_id')
        hinted=bool(identity or self.config.get('_pid_hint'))
        if pid is not None:
            current=next((m for m in instances if m['pid']==pid),None)
            if not hinted:
                if current:self.validate_process(current)
                return
            same=current is not None and (not identity or current.get('creation_id')==identity)
            if same and compatible(self.config['game'],current.get('game_hint')):return
        self.config['pid']=None;self.config.pop('creation_id',None)
        if not instances:return  # The connector explains that no emulator is open.
        game=self.config['game'];family=PROFILES[game].family
        # An emulator of another console is never a candidate.
        instances=[m for m in instances if m.get('family','3ds')==family]
        if not instances:return
        matches=[m for m in instances if m.get('game_hint') and compatible(game,m['game_hint'])] or [m for m in instances if not m.get('game_hint')]
        if not matches:self.validate_process(instances[0])
        if len(matches)>1:
            raise ValueError('Hay varios emuladores abiertos que pueden ser tu partida. Elígelo en «Emuladores abiertos» y pulsa Conectar.')
        self.config['pid']=matches[0]['pid'];self.config['_pid_hint']=True
        if matches[0].get('creation_id'):self.config['creation_id']=matches[0]['creation_id']

    def connect(self):
        self.close_reader()
        # Refuse a known incompatible title or reused PID before scanning RAM.
        if not self.factory and self.config['mode']=='memory':
            try:instances=list_emulator_instances()
            except OSError:instances=[]
            self.select_process(instances)
        profile=PROFILES[self.config.get('game','Ultra Moon 1.0')]
        if profile.name!=self.profile.name:
            # The profile changes only once its own history is open: otherwise a
            # retry would record this game's Pokémon in the previous game's file.
            self.open_progress(self.progress_suffix(profile.name),profile.name)
            self.profile=profile
            self.battle_log.reset()
            self.update(battle=None,game=profile.name,party=[None]*6,boxes={},stale=True)
            self._refresh_game_data()
        self.profile=profile;self.sun_box_base=None;self.gen7_probe=None
        self.scan_next=None;self.scan_verified=set();self.gen6_pending_boxes={};self.gen6_box_failed=False;self.gen6_probe=None;self.gen6_research_done=False
        self.update(connection={'status':'connecting','message':'Localizando RAM…'},stale=True,scan={'active':False,'completed':0})
        mode=self.config['mode']
        generation=self.config.get('_connection_generation',self.connection_generation)
        if self.factory:self.reader=self.factory(self.config)
        elif self.profile.family!='3ds':
            if mode!='memory':raise ValueError('GDB solo está disponible para los juegos de 3DS.')
            self.reader=open_reader(self.profile.name,self.config.get('pid'),self._cancel_predicate(generation))
            self.diagnostic={'game':self.profile.name,'process':self.reader.process.name}
        elif mode=='memory':
            # Both USUM games can relocate their party wrappers in Lime3DS.
            # Discover RAM independently of the selected game's display name;
            # selecting Ultra Sun must never be required to read Ultra Moon.
            self.reader=LimeProcessMemory(self.config.get('pid'),lambda msg:self.update(connection={'status':'connecting','message':msg}),dynamic=True,
                cancel=lambda:generation!=self.connection_generation or self.stop.is_set(),
                generation=self.profile.generation)
            self.profile=replace(self.profile,party_address=self.reader.party_address)
            self.diagnostic={'game':self.profile.name,
                             'party_address':hex(self.profile.party_address),
                             'discovery_mode':getattr(self.reader,'discovery_mode','unknown'),
                             'discovery':getattr(self.reader.process,'discovery_report',{})}
        else:
            self.reader=LimeGDB(self.config.get('port',24689));self.reader.identify();self.reader.resume()
        metadata=getattr(getattr(self.reader,'process',None),'metadata',None)
        try:self.validate_process(metadata)
        except ValueError:
            self.close_reader()
            raise
        if isinstance(metadata,dict):
            if type(metadata.get('pid')) is int:self.config['pid']=metadata['pid'];self.config['_pid_hint']=True
            if metadata.get('creation_id'):self.config['creation_id']=metadata['creation_id']
        # Gen6 box addresses are sourced from a third-party plugin, and must
        # pass complete, repeated encrypted PK6 validation before publication.
        # Validate a decoded team before reporting any Gen6 game as connected.
        if self.profile.family=='3ds' and self.profile.generation==6:
            party=decode_party(capture_party(self.reader,self.profile),max_species=721)
            if not any(party):
                raise ValueError('No se detectó equipo PK6 válido. Abre una partida con al menos un Pokémon y guarda diagnóstico.')
            # Start reading PC only after the party was independently
            # verified. Subsequent full scans refresh every 180 seconds.
            self.scan_next=1
            self.next_box_refresh_at=time.monotonic()+180.0
        else:
            self.scan_next=1
            self.next_box_refresh_at=time.monotonic()+180.0
        self.update(connection={'status':'connected','message':self._multigen_message() if self.profile.family!='3ds' else ('Gen6 · equipo conectado · 31 cajas con actualización automática' if self.profile.generation==6 else
            'Conectado · '+('Windows sin GDB' if mode=='memory' else 'GDB'))},
            box_verified=False,box_status='pending',
            scan={'active':True,'completed':0})
        # A locked session file must not tear down a healthy connection.
        try:
            self.save_session();self.session_save_error=None
        except OSError as exc:
            self.session_save_error=str(exc)[:200]
        if self.refresh_persist_warning():
            with self.condition:self.state['revision']+=1;self.condition.notify_all()
