/**
 * Endless map: prebuilt tiles placed chunk by chunk into one mutable window map. Pure: it runs in
 * the browser, in Node tests and in build scripts. See `docs/maps.md`, "Endless map".
 */

export {
  CHUNK_COLLECTIONS,
  TILE_M,
  chunkAt,
  chunkChoice,
  chunkKey,
  chunkOf,
  chunkPrefix,
  isSeamEdge,
  parseChunkKey,
  placeTile,
} from './chunk.js';
export {
  ENDLESS_MAP_ID,
  ENDLESS_TIME_LIMIT_S,
  ENDLESS_TRAFFIC_MAP_ID,
  WINDOW_HYSTERESIS_M,
  WINDOW_RINGS,
  applyToWindowMap,
  createWindowMap,
  isEndlessMapId,
  loadedChunks,
  windowChunks,
} from './window.js';
export {
  RING_SAMPLE_STEP_M,
  SEAM_JOIN_EPS_M,
  endlessMaxAgents,
  endlessSpawnRing,
  endlessTrafficConfig,
  endlessTrafficSetup,
  seamLinks,
} from './traffic.js';
