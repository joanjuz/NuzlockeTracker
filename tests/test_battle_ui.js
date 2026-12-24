'use strict';
// «Combate» tab: what each state shows, damage labels and escaping.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {scripts, slice, loadShared} = require('./ui_shared.js');

const nodes = {};
const node = id => nodes[id] ??= {id, hidden: false, open: false, innerHTML: '', textContent: '', contains: () => false, addEventListener() {}, querySelector: () => null};
const ctx = {
  console, URLSearchParams, $: node, document: {activeElement: null}, companionView: false, state: {game: 'Ultra Moon 1.0', party: []},
  analysisData: {types: [], chart: {Agua: {Fuego: 2, Planta: 0.5}, Normal: {Fantasma: 0}}}, TypeAnalysis: require('../web/analysis.js'),
  normalize: v => String(v).normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(), hpPercent: p => p.hp / p.max_hp * 100,
  setText: (n, text) => { n.textContent = text; }, multiplier: v => v + '×', getJSON: async () => ({moves: []}), openMoveSheet() {},
};
vm.createContext(ctx);
loadShared(ctx);
vm.runInContext(slice('app/detail.js', 'const learnsetCache', 'async function renderLearnset'), ctx);
vm.runInContext(scripts['app/battle.js'], ctx);

const HOSTILE = '<img src=x onerror=alert(1)>';
const move = (name, type, extra) => ({id: 55, name, type, category: 'Especial', uses: 1, ...extra});
const mon = extra => ({species_id: 6, form: 0, species: 'Charizard', level: 40, types: ['Fuego'], stages: {}, moves: [], ...extra});
const show = (battle, game = 'Ultra Moon 1.0') => {
  ctx.state = {game, party: [{encryption_constant: 7, nickname: HOSTILE}], battle};
  vm.runInContext('renderBattle();renderBattleMark()', ctx);
};

show(null);
assert.match(nodes['battle-status'].textContent, /Cuando empiece un combate/);
assert.ok(nodes['battle-field'].hidden && nodes['battle-live'].hidden && nodes['battle-learnset'].hidden);

const battle = {number: 1, open: true, verified: false, others: [],
  log: [{number: 1, side: 'rival', species: HOSTILE, move: move(HOSTILE)}],
  mine: [mon({identity: 7, hp: 10, max_hp: 40, stages: {ATQ: -1}, moves: [move('Placaje', 'Normal', {pp: 9})]})],
  rival: [mon({species: HOSTILE, hp_percent: 50, moves: [move('Surf', 'Agua'), move('Danza Lluvia', 'Agua', {category: 'Estado', uses: 0})]})]};
show(battle);
const rival = nodes['battle-rival'].innerHTML, mine = nodes['battle-mine'].innerHTML;
assert.equal((rival.match(/battle-effect/g) || []).length, 1, 'Los movimientos de estado no llevan eficacia');
assert.match(rival, /Muy eficaz · 2×/);
assert.match(rival, /Usado antes de abrir el tracker/);
assert.match(rival, /2 vistos; puede tener hasta 4/);
assert.match(mine, /ATQ −1/);
assert.match(mine, /9 PP/);
assert.equal(nodes['battle-unverified'].hidden, false);
assert.equal(nodes['battle-live'].hidden, false);
for (const id of ['battle-rival', 'battle-mine', 'battle-log']) assert.ok(!nodes[id].innerHTML.includes('<img src=x'), id + ' escapa el texto');

show({...battle, open: false, verified: true, rival: []});
assert.match(nodes['battle-status'].textContent, /Último combate/);
assert.match(nodes['battle-rival'].innerHTML, /Aparecerá cuando use su primer movimiento/);
assert.ok(nodes['battle-live'].hidden && nodes['battle-unverified'].hidden);

// Lo visto en otro combate: primero el que está en el campo y sin contar como usado ahora.
show({...battle, earlier: {at: '2026-12-24T10:00:00+00:00', times: 1, pokemon: [mon({species_id: 9, species: HOSTILE, moves: []}), mon({moves: [move('Surf', 'Agua')]})]}});
const earlier = nodes['battle-earlier'].innerHTML;
assert.match(earlier, /combate anterior · 24 dic 2026/);
assert.ok(earlier.indexOf('Charizard') < earlier.indexOf('No llegó a usar') && !earlier.includes('<img src=x'));
assert.match(earlier, /Ya lo usó/);
show(battle);
assert.equal(nodes['battle-earlier'].innerHTML, '');
console.log('test_battle_ui: OK');
