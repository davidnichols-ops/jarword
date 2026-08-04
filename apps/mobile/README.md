# Jarword Mobile

A React Native mobile app stub for [Jarword](../../README.md), the local-first
cognitive computing environment. This is a **stub**: the project structure,
navigation, and key screens are scaffolded with valid TypeScript, but it is not
expected to run without installing React Native / Expo dependencies and a
running Jarword server.

## What's here

```
apps/mobile/
├── app.json                  Expo-style app config (name, slug, orientation)
├── package.json              dependencies + scripts
├── tsconfig.json             React Native TypeScript config
├── README.md                 this file
├── __tests__/
│   └── App.test.tsx          structural render tests
└── src/
    ├── App.tsx               stack navigator + theme provider (entry)
    ├── api/
    │   └── client.ts         simplified Jarword server client
    ├── components/
    │   ├── NodeCard.tsx       graph node card (label, kind color, confidence)
    │   └── ThemeContext.tsx   dark/light theme provider (AsyncStorage mock)
    ├── screens/
    │   ├── HomeScreen.tsx     project list + quick actions + branding
    │   ├── GraphViewScreen.tsx  node list, search, tap-for-details modal
    │   ├── DocumentViewScreen.tsx  read-only markdown viewer + provenance
    │   └── SettingsScreen.tsx  theme toggle, user level, about
    └── types/
        └── index.ts          CogGraph types (mirror of web client)
```

## How to run

> The dependencies are **not** installed in this repo. These steps are what a
> developer would run to bring the stub to life.

```bash
cd apps/mobile

# Install dependencies
npm install

# Start the Expo dev server (requires Expo CLI / Expo Go on a device)
npm start
# or: npx expo start

# Type-check without emitting
npm run typecheck

# Run the structural tests
npm test
```

The app expects a Jarword server reachable at `http://localhost:8000` (override
with the `JARWORD_API_BASE` environment variable). When the server is not
available, every screen falls back to built-in mock data so the UI is still
navigable.

## Architecture overview

- **Navigation** — `@react-navigation/native-stack` with four screens:
  `Home`, `GraphView`, `DocumentView`, `Settings`. The root param list is
  typed in `src/App.tsx`.
- **Theming** — `ThemeContext` provides light/dark/system modes with a color
  palette including per-`NodeKind` colors. Persistence uses a mock
  AsyncStorage (a module-level `Map`) so the stub compiles without native
  modules; swap in `@react-native-async-storage/async-storage` for real
  persistence.
- **Data** — `src/api/client.ts` mirrors the web client's endpoints (projects,
  documents, graphs, query, patches) but trimmed to what the mobile stub
  needs. All calls fail gracefully to mock data.
- **Types** — `src/types/index.ts` is a mirror of `apps/web/src/types/index.ts`
  so the mobile and web clients share the same CogGraph IR shape.

## What's implemented vs planned

### Implemented (stub)
- Project structure and navigation wiring
- Home screen with project list and quick actions
- Graph view as a searchable node list with a tap-for-details modal showing
  connections
- Document viewer rendering a small subset of markdown (headings, paragraphs,
  bold) with provenance highlights and a source-snippet bar
- Settings: theme toggle (light/dark/system), user level selector, about
- `NodeCard` component with kind color chip and confidence bar
- Theme provider with light/dark palettes and per-kind colors
- Structural tests (App renders, HomeScreen renders)

### Planned (not in this stub)
- Real AsyncStorage persistence for theme + user level
- Full markdown rendering (replace the minimal inline parser with a real
  renderer such as `react-native-markdown-display`)
- Interactive graph canvas (force-directed layout) instead of a flat list
- GraphPatch submission UI (TD-11 compliant — author, intent, reason,
  verification, provenance on every node/edge)
- Cognitive cycle / explanation / timeline endpoints
- Async ingestion with job progress (SSE streaming)
- Offline cache of graphs and documents
- Push notifications for ingestion job completion
- Biometric lock for sensitive projects
