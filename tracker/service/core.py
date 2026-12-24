"""Headless tracker: one memory worker, versioned JSON snapshots."""
import copy
import json
import queue
import threading
import time
from pathlib import Path

from .. import diaglog
from ..battle_log import BattleLog
from ..rival_notes import RivalNotes
from ..catalog import Catalog
from ..game_data import GameDataManager
from ..level_caps_auto import LevelCapsAuto
from ..level_caps_source import LevelCapsSource
from ..multigen.rom_data import RomDataManager
from ..process_memory import DiscoveryCancelled
from ..profiles import GEN6_GAMES, PROFILES
from ..level_stages import LEVEL_CAP_ACTIONS, level_caps_view
from ..progress import RunProgress
from ..reference import ReferenceData
from ..templates import TemplateManager
from ..virtual_teams import VirtualTeamStore
from .battle import BattleMixin
from .connection import ConnectionMixin
from .enrichment import EnrichmentMixin
from .history import HistoryMixin
from .level_caps import LevelCapsMixin
from .polling import PollingMixin
from .polling_gen6 import Gen6PollingMixin
from .polling_gen7 import Gen7PollingMixin
from .state_store import StateStoreMixin

LOG=diaglog.get('service')


class TrackerService(StateStoreMixin, EnrichmentMixin, ConnectionMixin, PollingMixin, Gen6PollingMixin, Gen7PollingMixin, BattleMixin, HistoryMixin, LevelCapsMixin):
    def __init__(self,output,connector_factory=None):
        self.output=Path(output);self.catalog=Catalog();self.reference=ReferenceData();self.factory=connector_factory
        self.templates=TemplateManager(self.output.with_name('pk3ds-templates.json'),self.catalog)
        self.reference.template_moves=self.templates.data['moves']
        self.game_data=GameDataManager(self.output.with_name('definitive-game-data.json'))
        self.reference.game_data=self.game_data
        self.rom_data=RomDataManager(self.output.with_name('rom-data.json'))
        self.reference.rom_data=self.rom_data
        self.reference.game_provider=lambda:self.state['game']
        self.session_path=self.output.with_name('session-profile.json')
        self.condition=threading.Condition();self.commands=queue.Queue();self.stop=threading.Event();self.connection_generation=0;self.connection_lock=threading.Lock()
        # Disk problems are reported as a non-fatal warning and retried; they
        # must never stop the memory worker or drop in-memory history.
        self.state_save_error=None;self.session_save_error=None;self.persist_retry_at=0.0;self.last_internal_error=None
        # state.json is a restart cache: coalesce rapid HP changes into at most
        # one write per STATE_WRITE_INTERVAL. Deaths/progress are saved separately
        # and immediately by RunProgress.
        self.state_write_interval=1.0;self.last_state_write=0.0;self.state_dirty=False
        self.last_logged_connection=None;self.connection_log_times={}
        self.state={'schema_version':1,'revision':0,'game':'Ultra Moon 1.0','connection':{'status':'disconnected','message':'Conecta con la partida cargada.'},'party':[None]*6,'boxes':{},'selected_box':1,'scan':{'active':False,'completed':0},'stale':True}
        # Restore the last known party AND boxes after a restart. They remain
        # stale and can never be mistaken for a live emulator reading.
        if self.output.is_file():
            try:
                saved=json.loads(self.output.read_text(encoding='utf-8'))
                if isinstance(saved,dict) and saved.get('game') in PROFILES and isinstance(saved.get('boxes'),dict):
                    boxes=saved['boxes']
                    if len(boxes)<=40 and all(isinstance(k,str) and k.isdigit() and 1<=int(k)<=40 and isinstance(v,list) and len(v)==30 and all(m is None or isinstance(m,dict) for m in v) for k,v in boxes.items()):
                        self.state['game']=saved['game']
                        self.state['boxes']=copy.deepcopy(boxes)
                        party=saved.get('party')
                        if isinstance(party,list) and len(party)==6 and all(mon is None or isinstance(mon,dict) and type(mon.get('species_id')) is int and 1<=mon['species_id']<=1025 for mon in party):
                            self.state['party']=copy.deepcopy(party)
                        self.state['box_verified']=saved.get('box_verified') is True
                        if type(saved.get('selected_box')) is int and 1<=saved['selected_box']<=40:
                            self.state['selected_box']=saved['selected_box']
        # A damaged local cache must never prevent the tracker from starting.
            except (OSError,ValueError,TypeError):
                pass
        suffix=self.progress_suffix(self.state['game'])
        self.open_progress(suffix)
        self.state['progress']=copy.deepcopy(self.progress.data)
        self.state['level_caps']=level_caps_view(self.progress.data)
        self.state['level_caps_source']=self.level_caps_source.view(self.state['level_caps']['revision'])
        self.state['level_caps_auto']=self.level_caps_auto.view()
        self.profile=PROFILES[self.state['game']]
        self.reader=None;self.config=None;self.retry_at=0;self.scan_next=None;self.scan_verified=set();self.gen6_pending_boxes={};self.gen6_box_failed=False;self.gen6_probe=None;self.gen6_research_done=False;self.diagnostic=None;self.sun_box_base=None
        self.next_box_refresh_at=0.0;self.gen7_probe=None
        # What was seen of the current or last battle; only in memory, never in state.json.
        self.battle_log=BattleLog();self.state['battle']=None;self.gen6_located={}
        # Companion credentials already persist independently. Restore the emulator
        # selection without requiring the user to re-pair on every launch.
        if self.session_path.is_file():
            try:
                saved=json.loads(self.session_path.read_text(encoding='utf-8'))
                if saved.get('schema_version')==1:
                    self.config=self.valid_connection(saved.get('connection'))
                    # Only a hint: that emulator may have been closed since.
                    self.config['_pid_hint']=True
            except (OSError, ValueError, AttributeError):
                pass
        self.state['session_saved']=self.session_path.is_file() and self.config is not None
        self.state['templates']=self.templates.status()
        self.state['game_data']=self.game_data.status(self.state['game'])
        self.state['rom_data']={'active':self.rom_data.active(self.state['game'])}
        self.state['party']=[self.refresh_template(p) for p in self.state['party']]
        self.state['boxes']={k:[self.refresh_template(p) for p in box] for k,box in self.state['boxes'].items()}
        self.refresh_persist_warning()

    def open_progress(self,suffix,game=None):
        """Adventure record of one run and game, and the separate record of where its level caps came from."""
        self.progress=RunProgress(self.output.with_name(self.output.stem+suffix+'-progress.json'))
        self.level_caps_source=LevelCapsSource(self.output.with_name(self.output.stem+suffix+'-level-caps-source.json'))
        # Optional automatic stage advance: its switch lives in its own file, not in the stage list.
        self.level_caps_auto=LevelCapsAuto(self.output.with_name(self.output.stem+suffix+'-level-caps-auto.json'))
        # Saved virtual teams are local to this run and game; they are never part of the snapshot.
        if getattr(self,'rival_notes',None) is not None:self.rival_notes.close()
        self.rival_notes=RivalNotes(self.output.with_name(self.output.stem+suffix+'-rivals.json'))
        self.virtual_teams=VirtualTeamStore(self.output.with_name(self.output.stem+suffix+'-virtual-teams.json'),game or self.state['game'],self.output.parent.name)

    @staticmethod
    def progress_suffix(game):
        if game=='Ultra Moon 1.0':return ''
        if game=='Ultra Sun 1.0':return '-ultra-sun'
        if game in GEN6_GAMES or game in PROFILES and PROFILES[game].family!='3ds':
            import re
            return '-'+re.sub(r'[^a-z0-9]+','-',game.casefold()).strip('-')
        raise ValueError('Juego fuera de los perfiles conocidos')

    def update(self,*,live_party=False,**changes):
        with self.condition:
            live=not changes.get('stale',self.state['stale'])
            if (not live or changes.get('connection',self.state['connection']).get('status')!='connected'
                or ('party' in changes and not live_party)):
                # Any interruption (disconnect, game change, saved data) restarts the level-up baseline.
                self.level_caps_auto.reset()
            if 'party' in changes and live:
                self.progress.observe(changes['party'])
                if live_party and changes.get('connection',self.state['connection']).get('status')=='connected':
                    self.observe_level_caps_auto(changes['party'])
                else:
                    self.level_caps_auto.reset()
            if ('party' in changes or 'boxes' in changes) and not changes.get('stale',self.state['stale']):
                self.progress.remember(changes.get('party',self.state['party']),
                                       changes.get('boxes',self.state['boxes']))
            scan=changes.get('scan')
            box_count=self.profile.box_count
            if (isinstance(scan,dict) and scan.get('active') is False
                and scan.get('completed')==box_count and changes.get('box_verified') is True
                and self.scan_verified==set(range(1,box_count+1))
                and not changes.get('stale',self.state['stale'])
                and self.state['connection'].get('status')=='connected'):
                self.progress.observe_full_scan(changes.get('party',self.state['party']),
                                                changes.get('boxes',self.state['boxes']),
                                                box_count=box_count)
            changes['progress']=copy.deepcopy(self.progress.data)
            # Derived, read-only summary of the manual caps; RAM reading never uses it.
            changes['level_caps']=level_caps_view(self.progress.data)
            changes['level_caps_source']=self.level_caps_source.view(changes['level_caps']['revision'])
            changes['level_caps_auto']=self.level_caps_auto.view()
            changed=not all(self.state.get(k)==v for k,v in changes.items())
            if changed:
                self.log_transitions(changes)
                self.state.update(changes)
            warned=self.refresh_persist_warning()
            if not changed and not warned:return False
            # Publish to waiting readers first; a locked state.json (OneDrive,
            # antivirus) must not hide the live in-memory state.
            self.state['revision']+=1
            self.condition.notify_all()
            self.schedule_state_write()
            if self.refresh_persist_warning():
                self.state['revision']+=1;self.condition.notify_all()
            return True

    def log_transitions(self,changes):
        """Record only meaningful transitions; never full Pokémon data or secrets."""
        connection=changes.get('connection')
        if isinstance(connection,dict) and connection!=self.state.get('connection'):
            status=connection.get('status')
            # RAM search reports progress every 4 MB and failed reconnects repeat
            # every 3 s: log a transition once, then at most once a minute, so
            # the exported tail keeps the useful history.
            key=(status,'' if status=='connecting' else str(connection.get('message',''))[:200])
            now=time.monotonic()
            if key!=self.last_logged_connection and now-self.connection_log_times.get(key,-1e9)>=60:
                self.connection_log_times[key]=now
                if len(self.connection_log_times)>64:self.connection_log_times.clear()
                level=LOG.warning if status in ('error','retrying') else LOG.info
                level('Conexión: %s · %s',status,str(connection.get('message',''))[:200])
            self.last_logged_connection=key
        if 'game' in changes and changes['game']!=self.state.get('game'):
            LOG.info('Juego: %s',changes['game'])
        before=(self.state.get('progress') or {}).get('deaths') or {}
        after=(changes.get('progress') or {}).get('deaths') or {}
        for key in after.keys()-before.keys():
            record=after[key].get('pokemon') or {}
            LOG.info('Muerte registrada: %s (%s, origen %s)',record.get('species') or record.get('species_id'),
                     key,after[key].get('source','auto'))
        for key in before.keys()-after.keys():
            LOG.info('Muerte retirada (revivir): %s',key)
        failed=changes.get('last_command_error')
        if isinstance(failed,dict):
            LOG.warning('Comando %s rechazado: %s',failed.get('action'),failed.get('message'))

    def handle(self,cmd):
        action=cmd['action']
        if action=='save_session':
            self.save_session()
        elif action=='mark_dead':
            self.mark_dead(cmd)
        elif action=='revive':
            self.revive(cmd)
        elif action=='route_miss':
            self.set_route_miss(cmd)
        elif action=='route_trade':
            self.set_route_trade(cmd)
        elif action=='set_origin':
            self.set_origin(cmd)
        elif action=='mark_route':
            self.mark_route(cmd)
        elif action=='clear_route_mark':
            self.clear_route_mark(cmd)
        elif action in LEVEL_CAP_ACTIONS:
            self.apply_level_caps(cmd)
        elif action=='connect':self.config=cmd;self.retry_at=0;self.scan_next=None;self.connect()
        elif action=='disconnect':
            self.gen7_probe=None
            self.config=None;self.scan_next=None;self.gen6_pending_boxes={};self.gen6_probe=None;self.close_reader();self.update(connection={'status':'disconnected','message':'Desconectado'},stale=True,scan={'active':False,'completed':0})
        elif action=='box':self.update(selected_box=cmd['number'])
        elif action=='scan':
            if not self.reader:raise ValueError('Conecta el tracker antes de leer las cajas.')
            self.scan_verified=set();self.gen6_pending_boxes={};self.gen6_box_failed=False;self.gen6_probe=None;self.gen6_research_done=False
            self.gen7_probe=None
            self.scan_next=1;self.update(box_verified=False,box_status='pending',scan={'active':True,'completed':0})
        elif action=='cancel':self.scan_next=None;self.gen6_probe=None;self.gen7_probe=None;self.update(scan={'active':False,'completed':self.snapshot_fields('scan')['scan']['completed']})

    def handle_command(self,cmd):
        """User commands report their own errors; they are not connection errors."""
        if isinstance(cmd,dict) and cmd.get('action')=='connect':
            # Connection failures keep the connection status/retry handling.
            self.handle(cmd);return
        try:self.handle(cmd)
        except (ValueError,KeyError,TypeError,OSError) as exc:
            message=str(exc) if isinstance(exc,(ValueError,OSError)) and str(exc) else 'Comando inválido'
            self.update(last_command_error={'message':message,'at':time.time(),
                                            'action':cmd.get('action') if isinstance(cmd,dict) else None})

    def guarded(self,handler,*args):
        """Run an error handler without letting it escape the worker loop."""
        try:handler(*args)
        except Exception as exc:
            self.last_internal_error=repr(exc)[:200]
            LOG.exception('Fallo interno en %s',getattr(handler,'__name__','manejador'))

    def on_cancelled(self):
        self.close_reader();self.scan_next=None;self.retry_at=0

    def on_value_error(self,exc):
        # Without a reader this is a failed connection attempt: wait before
        # enumerating processes again instead of retrying every second.
        if not self.reader:self.retry_at=time.monotonic()+3
        # A torn RAM snapshot must not tear down a healthy transport.
        self.update(connection={'status':'connected' if self.reader else 'error','message':str(exc)},stale=True)

    def on_failure(self,exc):
        LOG.warning('Lectura interrumpida (%s): %s',type(exc).__name__,str(exc)[:200])
        details=getattr(exc,'diagnostic',None) or {}
        self.diagnostic={'game':self.profile.name,'mode':(self.config or {}).get('mode'),
                         'error':str(exc),**details}
        self.close_reader();self.scan_next=None;self.retry_at=time.monotonic()+3
        self.update(connection={'status':'retrying' if self.config else 'error','message':str(exc)},stale=True,scan={'active':False,'completed':0})

    def run(self):
        while not self.stop.is_set():
            try:
                try:cmd=self.commands.get(timeout=.15)
                except queue.Empty:cmd=None
                if cmd is not None:self.handle_command(cmd)
                if self.config and not self.reader and time.monotonic()>=self.retry_at:self.connect()
                if self.reader:
                    if self.scan_next is None and time.monotonic()>=self.next_box_refresh_at:
                        self.scan_next=1
                        self.next_box_refresh_at=time.monotonic()+180.0
                        self.update(scan={'active':True,'completed':0})
                    self.poll()
            except DiscoveryCancelled:
                self.guarded(self.on_cancelled)
            except ValueError as exc:
                self.guarded(self.on_value_error,exc)
            except Exception as exc:
                self.guarded(self.on_failure,exc)
            self.guarded(self.retry_persistence)
            self.guarded(self.flush_state)
            self.stop.wait(.35 if self.scan_next else .85)
        self.close_reader()
        self.guarded(self.flush_state,True)
