/** Basic structural tests for the Jarword mobile stub.
 *
 * These use react-test-renderer directly so they don't depend on a specific
 * jest preset being installed. They verify that the key components render
 * without throwing.
 */

import React from 'react'
import TestRenderer from 'react-test-renderer'

// We import the screens directly to avoid needing the full navigation
// container (which pulls in native modules). Each screen takes a `navigation`
// prop shaped like the NativeStackScreenProps navigation; we pass a stub.
const navStub = {
  navigate: jest.fn(),
  goBack: jest.fn(),
  setOptions: jest.fn(),
  dispatch: jest.fn(),
}

describe('App structure', () => {
  it('exports a default App component', () => {
    // Dynamic import to avoid pulling navigation native deps at module load.
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const AppModule = require('../src/App')
    expect(typeof AppModule.default).toBe('function')
  })

  it('HomeScreen renders without crashing', () => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const { HomeScreen } = require('../src/screens/HomeScreen')
    const tree = TestRenderer.create(
      // @ts-expect-error — stub navigation is intentionally partial
      <HomeScreen navigation={navStub} route={{ params: undefined }} />,
    )
    expect(tree.root).toBeDefined()
    // The home screen has a testID we can assert on.
    const found = tree.root.findAll(
      (node) => node.props && node.props.testID === 'home-screen',
    )
    expect(found.length).toBeGreaterThan(0)
    tree.unmount()
  })

  it('SettingsScreen renders without crashing', () => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const { SettingsScreen } = require('../src/screens/SettingsScreen')
    const tree = TestRenderer.create(
      // @ts-expect-error — stub navigation is intentionally partial
      <SettingsScreen navigation={navStub} route={{ params: undefined }} />,
    )
    expect(tree.root).toBeDefined()
    const found = tree.root.findAll(
      (node) => node.props && node.props.testID === 'settings-screen',
    )
    expect(found.length).toBeGreaterThan(0)
    tree.unmount()
  })

  it('GraphViewScreen renders without crashing', () => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const { GraphViewScreen } = require('../src/screens/GraphViewScreen')
    const tree = TestRenderer.create(
      // @ts-expect-error — stub navigation is intentionally partial
      <GraphViewScreen navigation={navStub} route={{ params: undefined }} />,
    )
    expect(tree.root).toBeDefined()
    const found = tree.root.findAll(
      (node) => node.props && node.props.testID === 'graph-screen',
    )
    expect(found.length).toBeGreaterThan(0)
    tree.unmount()
  })

  it('DocumentViewScreen renders without crashing', () => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const { DocumentViewScreen } = require('../src/screens/DocumentViewScreen')
    const tree = TestRenderer.create(
      // @ts-expect-error — stub navigation is intentionally partial
      <DocumentViewScreen navigation={navStub} route={{ params: undefined }} />,
    )
    expect(tree.root).toBeDefined()
    const found = tree.root.findAll(
      (node) => node.props && node.props.testID === 'document-screen',
    )
    expect(found.length).toBeGreaterThan(0)
    tree.unmount()
  })

  it('NodeCard renders a node with its label', () => {
    // eslint-disable-next-line @typescript-eslint/no-var-requires
    const { NodeCard } = require('../src/components/NodeCard')
    const node = {
      id: 'n1',
      label: 'Test Node',
      kind: 'concept',
      content: 'Some content',
      provenance: [],
      confidence: 0.8,
      attributes: {},
      created_at: '',
      updated_at: '',
    }
    const tree = TestRenderer.create(<NodeCard node={node} />)
    expect(tree.root).toBeDefined()
    const found = tree.root.findAll(
      (n) => n.props && n.props.testID === 'node-card-n1',
    )
    expect(found.length).toBe(1)
    tree.unmount()
  })
})
