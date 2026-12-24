"""Commands about the level-cap stages and their automatic change."""
from .. import diaglog
from ..level_stages import KEEP_CURRENT, MAX_STAGES, level_caps_view

LOG=diaglog.get('service')
# Optional last stage offered with a Randomizer proposal: the ceiling of the patch, not one of its checkpoints.
FINAL_STAGE_NAME='Después del último punto (techo del parche)'


class LevelCapsMixin:
    def observe_level_caps_auto(self,party):
        """Move to the stage that fits the team, or suggest the next one, from fresh party readings."""
        auto=self.level_caps_auto
        event=auto.decide(party,level_caps_view(self.progress.data))
        if event is None:return
        if event['kind']=='advance':
            self.progress.set_current_stage(event['to_stage']['id'])
            auto.watcher.reset()
        auto.event=event
        LOG.info('Límite de nivel: %s; etapa %s -> %s','avance automático' if event['kind']=='advance' else 'sugerencia',
                 event['from_stage']['name'],event['to_stage']['name'])

    def validate_level_caps(self,cmd):
        """Check a level-caps command against the current run without changing anything."""
        action=cmd.get('action')
        if action=='level_caps_set':
            self.progress.check_level_caps(cmd.get('stages'),cmd['current'] if 'current' in cmd else KEEP_CURRENT)
        elif action=='level_caps_current':
            if 'stage' not in cmd:raise ValueError('Falta la etapa vigente.')
            self.progress.check_current_stage(cmd['stage'])
        elif action=='level_caps_show':
            if type(cmd.get('show')) is not bool:raise ValueError('Opción de mostrar los límites inválida.')
            self.progress.check_level_caps_editable()
        elif action=='level_caps_auto':
            if type(cmd.get('enabled')) is not bool:raise ValueError('Indica si el avance automático se activa o se desactiva.')
            self.level_caps_auto.check_writable()
        elif action=='level_caps_accept_proposal':
            self.level_caps_proposal_stages(cmd)
        elif action=='level_caps_dismiss_proposal':
            if type(cmd.get('dismissed')) is not bool:raise ValueError('Indica si la propuesta se descarta o se recupera.')
            self.level_caps_proposal(cmd)
            self.level_caps_source.check_writable()
        else:
            raise ValueError('Acción de límites de nivel inválida')

    def level_caps_proposal(self,cmd):
        """The Randomizer proposal the command refers to; ValueError when it is not the one loaded now.

        The command names the game, the imported data and the patch table it was reviewed against, so a
        confirmation given for another run, game or file can never be applied to this one.
        """
        game=self.state['game']
        manager=getattr(self,'game_data',None)
        proposal=manager.level_caps(game) if manager is not None else None
        if not proposal or proposal['state']!='proposal':
            raise ValueError('No hay una propuesta de límites de Definitive Randomizer para esta partida y juego.')
        if (cmd.get('game')!=game or cmd.get('dataFingerprint')!=manager.status(game)['fingerprint']
                or cmd.get('capsFingerprint')!=proposal['fingerprint'] or cmd.get('tableSha256')!=proposal['tableSha256']):
            raise ValueError('La propuesta que revisaste ya no es la vigente: cambió la partida, el juego o los datos importados. Vuelve a revisarla.')
        return proposal

    def level_caps_proposal_stages(self,cmd):
        """Stages an accepted proposal would save, checked against the list that was reviewed. Changes nothing."""
        proposal=self.level_caps_proposal(cmd)
        if type(cmd.get('finalStage')) is not bool:raise ValueError('Indica si se añade la etapa final de nivel 100.')
        self.progress.check_level_caps_editable()
        view=level_caps_view(self.progress.data)
        if cmd.get('listRevision')!=view['revision']:
            raise ValueError('Las etapas de la partida cambiaron mientras revisabas la propuesta. Vuelve a revisarla.')
        if view['stages'] and cmd.get('replace') is not True:
            raise ValueError('Confirma que quieres reemplazar las etapas actuales de la partida.')
        stages=[dict(stage) for stage in proposal['stages']]
        if cmd['finalStage']:
            # Derived from the ceiling of the patch, never one of its checkpoints; only on request.
            stages.append({'name':FINAL_STAGE_NAME,'cap':proposal['ceiling']})
        if len(stages)>MAX_STAGES:
            raise ValueError(f'La propuesta con la etapa final tendría {len(stages)} etapas; el máximo es {MAX_STAGES}. No se recorta.')
        self.progress.check_level_caps(stages)
        self.level_caps_source.check_writable()
        return proposal,stages

    def accept_level_caps_proposal(self,cmd):
        proposal,stages=self.level_caps_proposal_stages(cmd)
        status=self.game_data.status(self.state['game'])
        # No current stage is chosen: every stage is new, so the previous current one (if any) is only reported.
        self.progress.set_level_caps(stages)
        view=level_caps_view(self.progress.data)
        try:
            self.level_caps_source.record_accept({'source':'definitive-game-data','blockVersion':1,
                'producer':{'id':status['producer']['id'],'version':status['producer']['version']},
                'game':self.state['game'],'dataFingerprint':status['fingerprint'],'capsFingerprint':proposal['fingerprint'],
                'tableSha256':proposal['tableSha256'],'checkpoints':proposal['count'],'finalStage':cmd['finalStage'],
                'listRevision':view['revision']})
        except OSError as exc:
            self.update()
            raise ValueError('Las etapas se reemplazaron, pero no se pudo guardar su procedencia: '+str(exc)[:160]) from exc
        return True

    def apply_level_caps(self,cmd):
        # Validated again here: the run may have changed since the HTTP check.
        self.validate_level_caps(cmd)
        action=cmd['action']
        if action=='level_caps_accept_proposal':
            changed=self.accept_level_caps_proposal(cmd)
        elif action=='level_caps_dismiss_proposal':
            proposal=self.level_caps_proposal(cmd)
            changed=self.level_caps_source.record_dismiss(proposal['fingerprint'],proposal['tableSha256'] if cmd['dismissed'] else None)
        elif action=='level_caps_auto':
            try:changed=self.level_caps_auto.set_enabled(cmd['enabled'])
            except OSError as exc:raise ValueError('No se pudo guardar la opción de avance automático: '+str(exc)[:160]) from exc
        elif action=='level_caps_set':
            changed=self.progress.set_level_caps(cmd['stages'],cmd['current'] if 'current' in cmd else KEEP_CURRENT)
            # A manual edit always wins: the automatic notice no longer describes the current stage.
            changed=changed or self.level_caps_auto.event is not None;self.level_caps_auto.event=None
        elif action=='level_caps_current':
            changed=self.progress.set_current_stage(cmd['stage'])
            changed=changed or self.level_caps_auto.event is not None;self.level_caps_auto.event=None
        else:
            changed=self.progress.set_level_caps_shown(cmd['show'])
        if action in ('level_caps_set','level_caps_current','level_caps_accept_proposal'):
            self.level_caps_auto.chosen_by_hand(self.state.get('party'),level_caps_view(self.progress.data))
        if changed:
            self.update()
