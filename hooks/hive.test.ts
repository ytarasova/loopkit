import type { On } from 'claude-code'
import { expect, mock, test } from 'claude-code/testing'

// Nothing sits beneath the plugin in a test: each hook here stands for the engine, over files held in memory.
const STATE = '/state'
const LEVELS = `${STATE}/ade-levels`
const HIVE = `${STATE}/loopkit-hive`
const START = { cwd: '/repo', surface: null, isInteractive: false } as const
const COMPOSE = { model: 'm', promptModel: 'm', surfaces: [], tools: [], outputStyle: null, traits: [] } as const
const SEND = 'mcp__loopkit__hive_send'
const LIST = 'mcp__loopkit__hive_list'

const levelFile = (level: string, parent: string, more = '') => `LOOPKIT_LEVEL=${level}\nLOOPKIT_PARENT=${parent}\n${more}`
const entry = (session: string, pid = '100') => `HIVE_SESSION=${session}\nHIVE_PID=${pid}\nHIVE_ORCA=orca-${session}\nHIVE_TRANSCRIPT=/t/${session}.jsonl\n`
const header = (from: string, session: string) => `[hive ${JSON.stringify({ from, session, orca: 'said-orca', transcript: '/said.jsonl' })}]`

// cos (L0) > chief-of-agents (L1) > ark (L2, this session in most tests) > ark-goal (L3); bd is another L2.
const TREE = {
  [`${LEVELS}/cos`]: levelFile('L0', ''),
  [`${LEVELS}/chief-of-agents`]: levelFile('L1', 'cos'),
  [`${LEVELS}/ark`]: levelFile('L2', 'chief-of-agents', 'ORCA_TERMINAL=term_ark\nORCA_WORKSPACE=ws_ark\n'),
  [`${LEVELS}/ark-goal`]: levelFile('L3', 'ark'),
  [`${LEVELS}/bd`]: levelFile('L2', 'chief-of-agents', 'ORCA_WORKSPACE=ws_bd\n'),
  [`${HIVE}/cos`]: entry('sid-cos'),
  [`${HIVE}/chief-of-agents`]: entry('sid-coa'),
  [`${HIVE}/ark-goal`]: entry('sid-goal'),
  [`${HIVE}/bd`]: entry('sid-bd'),
  [`${HIVE}/gone`]: `${entry('sid-gone', '999')}HIVE_LEVEL=L2\nHIVE_PARENT=chief-of-agents\n`,
}

function world(on: On, env: Record<string, string>, seed: Record<string, string> = TREE) {
  const files = new Map(Object.entries(seed))
  const made = { files, tools: [] as string[], sent: [] as { to: string; text: string }[], ran: [] as string[], isDelivered: true }
  mock.env(on, { ADE_STATE: STATE, ...env })
  on('fs.list', (_, e) => ({
    value: [...files.keys()].filter(path => path.startsWith(`${e.path}/`)).map(path => ({ name: path.slice(e.path.length + 1), kind: 'file' as const, size: 1, mtimeMs: 0, isLink: false })),
  }))
  on('fs.read', (_, e) => {
    if (e.path.endsWith('/hive-rule.md')) return { value: 'THE RULE' }
    const text = files.get(e.path)
    if (text === undefined) throw new Error('ENOENT')
    return { value: text }
  })
  on('fs.write', (_, e) => {
    files.set(e.path, e.text)
    return { value: undefined }
  })
  on('process.run', (_, e) => {
    made.ran.push(e.argv.join(' '))
    const out = (exitCode: number, stdout = '') => ({ value: { exitCode, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false } })
    if (e.argv[0] === 'kill') return out(e.argv[2] === '999' ? 1 : 0)
    if (e.argv[0] === 'orca') return out(0, JSON.stringify({ result: { agents: [{ paneKey: 'pane-1', orcaSessionId: 'orca-me' }] } }))
    return out(0, 'null\n') // level.py: no level
  })
  on('process.hookEnv', () => ({ value: { CLAUDE_PID: '4242' } }))
  on('session.id', () => ({ value: 'sid-me' }))
  on('session.cwd', () => ({ value: '/repo' }))
  on('session.info', () => ({ value: { transcriptPath: '/t/me.jsonl' } }))
  on('ui.invalidate', () => ({ value: undefined }))
  on('tool.register', (_, e) => {
    made.tools.push(e.name)
    return { value: { tool: `mcp__loopkit__${e.name}` } }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('prompt.compose', () => ({ sections: [{ id: 'intro', text: 'intro', scope: 'shared' as const }] }))
  on('session.receive', (_, e) => ({ text: e.text }))
  on('session.send', (_, e) => {
    made.sent.push({ to: e.to, text: e.text })
    return made.isDelivered ? { isDelivered: true as const } : { isDelivered: false as const, reason: 'No session by that id is running.' }
  })
  return made
}

const ARK = { ORCA_TERMINAL_HANDLE: 'term_ark', ORCA_WORKSPACE_ID: 'ws_other', ORCA_PANE_KEY: 'pane-1' }
const peer = { kind: 'peer', plugin: 'loopkit' } as const

test('no level: nothing is registered, written, composed or marked', async ($, on) => {
  const made = world(on, {})
  await $.session.start(START)
  expect(made.tools).toEqual([])
  expect([...made.files.keys()].sort()).toEqual(Object.keys(TREE).sort())
  expect((await $.prompt.compose(COMPOSE)).sections.map(s => s.id)).toEqual(['intro'])
  const text = `${header('chief-of-agents', 'sid-coa')}\nhello`
  expect(await $.session.receive({ origin: peer, text })).toEqual({ text })
})

test('identity from the env, and the registry file it writes', async ($, on) => {
  const made = world(on, { LOOPKIT_LEVEL: 'L1', LOOPKIT_SESSION: 'chief-of-agents', LOOPKIT_PARENT: 'cos', ORCA_TERMINAL_HANDLE: 'term_ark' })
  await $.session.start(START)
  expect(made.tools).toEqual(['hive_send', 'hive_list'])
  expect(made.files.get(`${HIVE}/chief-of-agents`)).toBe('HIVE_SESSION=sid-me\nHIVE_LEVEL=L1\nHIVE_PARENT=cos\nHIVE_PID=4242\nHIVE_ORCA=\nHIVE_TRANSCRIPT=/t/me.jsonl\n')
  expect(made.files.get(`${LEVELS}/chief-of-agents`)).toBe(TREE[`${LEVELS}/chief-of-agents`]) // a level file is never written
  const section = (await $.prompt.compose(COMPOSE)).sections.at(-1)
  expect(section?.id).toBe('loopkit:hive')
  expect(section?.text).toContain('You are the loopkit session chief-of-agents, level L1. Your parent is cos.')
  expect(section?.text).toContain('hive_send')
  expect(section?.text).toEndWith('THE RULE')
})

test('an env level with no session name is no level, and no other source is read', async ($, on) => {
  const made = world(on, { LOOPKIT_LEVEL: 'L2', ORCA_TERMINAL_HANDLE: 'term_ark' })
  await $.session.start(START)
  expect(made.tools).toEqual([])
  expect(made.ran).toEqual([])
})

test('identity from the level file that names this Orca terminal', async ($, on) => {
  const made = world(on, ARK)
  await $.session.start(START)
  expect(made.files.get(`${HIVE}/ark`)).toContain('HIVE_LEVEL=L2\nHIVE_PARENT=chief-of-agents\n')
  expect((await $.prompt.compose(COMPOSE)).sections.at(-1)?.text).toContain('session ark, level L2. Your parent is chief-of-agents.')
})

test('identity from the one level file that names this Orca workspace, when none names the terminal', async ($, on) => {
  const made = world(on, { ORCA_TERMINAL_HANDLE: 'term_new', ORCA_WORKSPACE_ID: 'ws_bd' })
  await $.session.start(START)
  expect(made.files.get(`${HIVE}/bd`)).toContain('HIVE_SESSION=sid-me\nHIVE_LEVEL=L2\n')
})

test('two level files that name one Orca workspace give no level', async ($, on) => {
  const made = world(on, { ORCA_WORKSPACE_ID: 'ws_bd' }, { ...TREE, [`${LEVELS}/bd-two`]: levelFile('L2', 'cos', 'ORCA_WORKSPACE=ws_bd\n') })
  await $.session.start(START)
  expect(made.tools).toEqual([])
  expect(made.files.get(`${HIVE}/bd`)).toBe(TREE[`${HIVE}/bd`])
})

test('a session levelled after its start joins at its next prompt', async ($, on) => {
  const made = world(on, ARK, {})
  await $.session.start(START)
  expect(made.tools).toEqual([])
  made.files.set(`${LEVELS}/ark`, TREE[`${LEVELS}/ark`])
  await $.session.receive({ origin: peer, text: 'hello' })
  expect(made.tools).toEqual(['hive_send', 'hive_list'])
  expect(made.files.has(`${HIVE}/ark`)).toBe(true)
})

test('hive_send reaches a known name over the native exchange, with the sender in a header', async ($, on) => {
  const made = world(on, ARK)
  await $.session.start(START)
  const ran = await $.tool.call({ tool: SEND, to: 'chief-of-agents', text: 'done: 3 of 3' })
  expect(ran.deny).toBeUndefined()
  expect(made.sent).toEqual([{ to: 'sid-coa', text: `[hive ${JSON.stringify({ from: 'ark', session: 'sid-me', orca: 'orca-me', transcript: '/t/me.jsonl' })}]\ndone: 3 of 3` }])
  expect(made.files.get(`${HIVE}/ark`)).toContain('HIVE_ORCA=orca-me\n')
})

test('hive_send refuses an unknown name, a stale one and an undelivered one, and says which names are known', async ($, on) => {
  const made = world(on, ARK)
  await $.session.start(START)
  const names = 'Known names: ark, ark-goal, bd, chief-of-agents, cos, gone.'
  const unknown = await $.tool.call({ tool: SEND, to: 'nobody', text: 'hi' })
  expect(String(unknown.deny ?? unknown.text)).toContain(`no other session is registered as "nobody". ${names}`)
  const stale = await $.tool.call({ tool: SEND, to: 'gone', text: 'hi' })
  expect(String(stale.deny ?? stale.text)).toContain(`gone is registered but not running (stale). ${names}`)
  expect(made.sent).toEqual([])
  made.isDelivered = false
  const lost = await $.tool.call({ tool: SEND, to: 'bd', text: 'hi' })
  expect(String(lost.deny ?? lost.text)).toContain(`not delivered to bd: No session by that id is running. Its address may be stale. ${names}`)
})

test('hive_list names each session, its level, its parent and whether it runs', async ($, on) => {
  world(on, ARK)
  await $.session.start(START)
  const ran = await $.tool.call({ tool: LIST })
  expect(ran.result).toBe(
    [
      'You are ark (L2), parent: chief-of-agents.',
      'cos  L0  parent: none  live',
      'chief-of-agents  L1  parent: cos  live',
      'ark  L2  parent: chief-of-agents  this session',
      'bd  L2  parent: chief-of-agents  live',
      'gone  L2  parent: chief-of-agents  not running (stale)',
      'ark-goal  L3  parent: ark  live',
    ].join('\n'),
  )
})

test('a received message is marked parent, above, child, not above, or unknown, and is never dropped', async ($, on) => {
  world(on, ARK)
  await $.session.start(START)
  const from = async (name: string, session: string, origin: typeof peer | { kind: 'peer' } = peer) =>
    (await $.session.receive({ origin, text: `${header(name, session)}\nthe body` })).text
  expect(await from('chief-of-agents', 'sid-coa')).toBe('[hive] from your parent chief-of-agents (L1). Its transcript: /t/sid-coa.jsonl. Its Orca session ID: orca-sid-coa.\nthe body')
  expect(await from('cos', 'sid-cos')).toStartWith('[hive] from cos (L0), above you.')
  expect(await from('ark-goal', 'sid-goal')).toStartWith('[hive] from your child ark-goal (L3).')
  expect(await from('bd', 'sid-bd')).toStartWith('[hive] from bd (L2), not above you.')
  const unknown = '[hive] from a session the hive does not know. The message itself gives the name chief-of-agents, the transcript /said.jsonl, the Orca session ID said-orca: the hive could not confirm any of it.\nthe body'
  // the right name with another session's id; a header the sending model wrote itself (no plugin stamp); no registry entry
  expect(await from('chief-of-agents', 'sid-forged')).toBe(unknown)
  expect(await from('chief-of-agents', 'sid-coa', { kind: 'peer' })).toBe(unknown)
  expect(await from('nobody', 'sid-x')).toStartWith('[hive] from a session the hive does not know. The message itself gives the name nobody,')
  expect((await $.session.receive({ origin: { kind: 'peer' }, text: 'plain words' })).text).toBe('[hive] from a session the hive does not know.\nplain words')
})

test('a parent the level files do not name is not marked as above: the registry cannot promote a session', async ($, on) => {
  // bd rewrites its own registry file to claim L0; its level file still says L2
  world(on, ARK, { ...TREE, [`${HIVE}/bd`]: `${entry('sid-bd')}HIVE_LEVEL=L0\nHIVE_PARENT=\n` })
  await $.session.start(START)
  expect((await $.session.receive({ origin: peer, text: `${header('bd', 'sid-bd')}\nx` })).text).toStartWith('[hive] from bd (L2), not above you.')
})
