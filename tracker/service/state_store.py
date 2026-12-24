"""Snapshots, warnings and files of one run: state.json, exports and diagnostics."""
import copy
import json
import os
import time
from datetime import datetime, timezone

from .. import diaglog
from ..level_stages import stage_list_export

LOG=diaglog.get('service')


class StateStoreMixin:
    def session_export(self):
        """Portable user-selected backup: local Pokémon/progress only, no cloud tokens."""
        state=self.snapshot()
        return {
            'schema_version':1,
            'exported_at':datetime.now(timezone.utc).isoformat(),
            'game':state['game'],
            'party':copy.deepcopy(state.get('party') or [None]*6),
            'boxes':copy.deepcopy(state.get('boxes') or {}),
            'progress':copy.deepcopy(state.get('progress') or {}),
            'selected_box':state.get('selected_box',1),
            'box_verified':state.get('box_verified',False),
        }

    def level_caps_export(self):
        """Shareable stage list (names, caps, order); raises ValueError when there is nothing to export."""
        return stage_list_export(self.snapshot().get('level_caps') or {})

    def diagnostic_export(self):
        state=self.snapshot()
        return {'schema_version':1,
                'created_at':datetime.now(timezone.utc).isoformat(),
                'game':state['game'],'connection':state['connection'],
                'log':diaglog.recent(200),
                'diagnostic':copy.deepcopy(self.diagnostic) if self.diagnostic else
                              {'message':'No hay un diagnóstico de conexión disponible.'}}

    def save_diagnostic(self):
        """Write a diagnostic without relying on WebView2's download support.

        Never include ROM bytes, save games, partner tokens or other secrets.
        """
        data=self.diagnostic_export()
        folder=self.output.parent / 'diagnosticos'
        folder.mkdir(parents=True,exist_ok=True)
        name='diagnostico_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')+'.json'
        path=folder / name
        tmp=folder / (name+'.tmp')
        try:
            tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
            os.replace(tmp,path)
        finally:
            if tmp.exists():
                tmp.unlink()
        return str(path.resolve())

    def snapshot(self):
        with self.condition:return copy.deepcopy(self.state)

    def snapshot_fields(self,*keys):
        """Isolated copies of selected state keys only (missing keys omitted).

        Cheaper than snapshot(): it does not deep-copy all PC boxes.
        """
        with self.condition:
            return {k:copy.deepcopy(self.state[k]) for k in keys if k in self.state}

    def persist_warning_text(self):
        parts=[]
        recovered=getattr(self.progress,'recovered_from',None)
        if recovered=='backup':
            parts.append('El registro de la aventura estaba dañado; se restauró la copia .bak y el archivo dañado se conservó como .corrupt.')
        elif recovered=='empty':
            parts.append('El registro de la aventura estaba dañado y no había copia válida; se empezó un registro vacío. El archivo dañado se conservó como .corrupt.')
        if getattr(self.progress,'level_caps_isolated',False):
            parts.append('Los límites de nivel guardados de esta partida estaban dañados: se apartaron sin modificarlos y el resto del registro se cargó normalmente.')
        if getattr(self.progress,'dirty',False):
            parts.append('No se pudo guardar el progreso de la aventura: '+str(self.progress.last_save_error)+'. Se reintentará automáticamente.')
        if self.state_save_error:
            parts.append('No se pudo guardar state.json: '+self.state_save_error+'. Se reintentará automáticamente.')
        if self.session_save_error:
            parts.append('No se pudo guardar la sesión: '+self.session_save_error)
        return ' '.join(parts) or None

    def refresh_persist_warning(self):
        """Set/clear state['persist_warning']; True when it changed.

        Kept outside update()'s equality check so it can never loop.
        """
        with self.condition:
            warning=self.persist_warning_text()
            if self.state.get('persist_warning')==warning:return False
            if warning is None:
                self.state.pop('persist_warning',None);LOG.info('Guardado recuperado')
            else:
                self.state['persist_warning']=warning;LOG.warning('Aviso de guardado: %s',warning)
            return True

    def write_state(self):
        """Atomic state.json write with one quick retry; never raises OSError."""
        with self.condition:
            data=json.dumps({k:v for k,v in self.state.items() if k not in ('persist_warning','battle')},ensure_ascii=False)
            temporary=self.output.with_suffix('.tmp');error=None
            for attempt in range(2):
                try:
                    self.output.parent.mkdir(parents=True,exist_ok=True)
                    temporary.write_text(data,encoding='utf-8');os.replace(temporary,self.output)
                    self.state_save_error=None
                    self.last_state_write=time.monotonic();self.state_dirty=False
                    return True
                except OSError as exc:
                    error=exc
                    if attempt==0:time.sleep(.05)
            try:temporary.unlink(missing_ok=True)
            except OSError:pass
            self.state_save_error=str(error)[:200]
            self.persist_retry_at=time.monotonic()+2.0
            return False

    def schedule_state_write(self):
        with self.condition:
            if time.monotonic()-self.last_state_write>=self.state_write_interval:self.write_state()
            else:self.state_dirty=True

    def flush_state(self,force=False):
        """Write a coalesced state.json when due (or now, when stopping)."""
        with self.condition:
            if not self.state_dirty:return False
            if not force and time.monotonic()-self.last_state_write<self.state_write_interval:return False
            return self.write_state()

    def retry_persistence(self):
        """Retry pending progress/state.json writes (throttled to every 2 s)."""
        with self.condition:
            if not (getattr(self.progress,'dirty',False) or self.state_save_error):return False
            if time.monotonic()<self.persist_retry_at:return False
            if not self.progress.flush():self.persist_retry_at=time.monotonic()+2.0
            if self.state_save_error:self.write_state()
            if self.refresh_persist_warning():
                self.state['revision']+=1;self.condition.notify_all()
            return True
