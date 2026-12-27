#!/usr/bin/env node
// Tests for the card's pure functions: how the card configuration is merged over the generated map.
//   node tools/test-card.mjs
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

// objects built inside the vm have another prototype: compare their JSON
const same = (a, b) => assert.equal(JSON.stringify(a), JSON.stringify(b));

let Card;
const sandbox = { HTMLElement: class {}, customElements: { get: () => undefined, define: (_, c) => { Card = c; } }, console };
sandbox.window = sandbox;
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync('home-flow-explorer.js', 'utf8'), sandbox);

const auto = {
  title: 'Auto',
  nodes: [{id: 'a', name: 'A'}, {id: 'b', name: 'B'}, {id: 'c', name: 'C'}],
  boxes: [],
  edges: [['a', 'b', 'cable'], ['b', 'c', 'wifi']],
  scenarios: [
    {id: 's1', title: 'one', steps: [{title: 'x', path: ['a', 'b']}]},
    {id: 's2', title: 'two', steps: [{title: 'y', path: ['b', 'c']}]},
  ],
  layout: {desktop: {nodes: {a: [10, 20, 'd'], b: [30, 40, 'd']}}},
};
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

test('nothing in the card keeps the generated map', () => {
  const m = Card.merge(auto, {});
  assert.equal(m.edges.length, 2);
  assert.equal(m.scenarios.length, 2);
  same(m.layout.desktop.nodes.a, [10, 20, 'd']);
});
test('a node with the same id is changed, a new one is added', () => {
  const m = Card.merge(auto, {nodes: [{id: 'a', name: 'Renamed'}, {id: 'z', name: 'New'}]});
  assert.equal(m.nodes.find(n => n.id == 'a').name, 'Renamed');
  assert.equal(m.nodes.length, 4);
});
test('an edge for the same pair replaces the generated one, in either direction', () => {
  const m = Card.merge(auto, {edges: [['c', 'b', 'cable'], ['a', 'c', 'internet']]});
  assert.equal(m.edges.length, 3);
  same(m.edges[1], ['c', 'b', 'cable']);
  same(m.edges[2], ['a', 'c', 'internet']);
});
test('hide drops a node, its edges and the flows through it', () => {
  const m = Card.merge(auto, {hide: ['c']});
  assert.equal(m.nodes.length, 2);
  assert.equal(m.edges.length, 1);
  same(m.scenarios.map(s => s.id), ['s1']);
});
test('hide_edges drops the link and the flows that used it', () => {
  const m = Card.merge(auto, {hide_edges: [['c', 'b']]});
  assert.equal(m.edges.length, 1);
  assert.equal(m.nodes.length, 3);
  same(m.scenarios.map(s => s.id), ['s1']);
});
test('a scenario with the same id keeps its generated steps unless it brings its own', () => {
  const m = Card.merge(auto, {scenarios: [{id: 's1', title: 'Better title'}]});
  const s = m.scenarios.find(x => x.id == 's1');
  assert.equal(s.title, 'Better title');
  assert.equal(s.steps.length, 1);
});
test('layout: positions in the card win over the saved ones, per node', () => {
  const m = Card.merge(auto, {layout: {desktop: {nodes: {a: [1, 2, 'u']}}, mobile: {nodes: {c: [5, 6, 'l']}}}});
  same(m.layout.desktop.nodes, {a: [1, 2, 'u'], b: [30, 40, 'd']});
  same(m.layout.mobile.nodes, {c: [5, 6, 'l']});
});
test('mergeLayout with nothing gives nothing', () => {
  assert.equal(Card.mergeLayout(undefined, undefined), null);
});
test('certainty: a read step over an assumed link is only likely, and your own link settles it', () => {
  const edges = [['a', 'b', 'cable'], ['b', 'c', 'wifi', 'guess']];
  const step = (path, certainty) => ({title: 'x', path, certainty});
  assert.equal(Card.certainty(step(['a', 'b'], 'read'), edges), 'read');
  assert.equal(Card.certainty(step(['a', 'b', 'c'], 'read'), edges), 'guess');
  assert.equal(Card.certainty(step(['c', 'b'], 'unread'), edges), 'unread');
  assert.equal(Card.certainty(step(['a', 'b', 'c']), edges), '');
  const m = Card.merge({...auto, edges}, {edges: [['b', 'c', 'cable']]});
  assert.equal(Card.certainty(step(['a', 'b', 'c'], 'read'), m.edges), 'read');
});
test('reach: a flow stays local only when all of it was read', () => {
  const st = (certainty, out) => ({path: ['a'], certainty, out});
  assert.equal(Card.reach({steps: [st('read')]}), 'in');
  assert.equal(Card.reach({steps: [st('read'), st('unread')]}), 'na');
  assert.equal(Card.reach({steps: [st('unread'), st('read', true)]}), 'out');
  assert.equal(Card.reach({out: true, steps: [st('read')]}), 'out');
  assert.equal(Card.reach({steps: [{path: ['a']}]}), 'in');
});

let failed = 0;
for (const [name, fn] of tests) {
  try { fn(); console.log('ok  ', name); } catch (e) { failed++; console.log('FAIL', name, '\n    ', e.message); }
}
process.exit(failed ? 1 : 0);
