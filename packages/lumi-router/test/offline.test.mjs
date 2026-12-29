import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readFileSync, statSync } from 'node:fs'
import { DeterministicClassifier, normalizeTierOverride } from '../src/classifier.ts'
const root = new URL('../../../', import.meta.url)
const read = p => JSON.parse(readFileSync(new URL(p, root), 'utf8'))
const select = (content, opts = {}) => new DeterministicClassifier().classify({
  body: {messages: [{role: 'user', content}]}, longctxTokenThreshold: 30, ...opts
})
test('short ordinary request', () => assert.equal(select('Plan a walk'), 'lumi/ops'))
test('code before long context', () => assert.equal(select('npm test ' + 'a'.repeat(800)), 'lumi/builder'))
test('long plain text', () => assert.equal(select('z'.repeat(800)), 'lumi/longctx'))
test('unknown override is not a tier', () => assert.equal(normalizeTierOverride('missing', new Set(['lumi/ops'])), undefined))
test('starter contains no values, transport or deployment targets', () => {
  const pack = read('packages/lumi-fleet/starter.json')
  assert.deepEqual(Object.keys(pack).sort(), ['config_keys','files','format','skills'])
  assert.deepEqual(pack.config_keys, ['agent.max_turns','model.default','model.provider'])
  assert.equal(pack.format, 1)
  assert.deepEqual(pack.files, ['classifier','types'].map(k => ({from:`packages/lumi-router/src/${k}.ts`, to:`router/src/${k}.ts`})))
  assert.deepEqual(pack.skills, [{slug:'lumi-workspace',path:'plugins/lumi/skills/lumi-workspace',license:'MIT'}])
  for (const path of [...pack.files.map(f=>f.from), pack.skills[0].path + '/SKILL.md']) {
    assert.ok(statSync(new URL(path, root)).isFile())
  }
})
