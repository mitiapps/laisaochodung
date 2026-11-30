/**
 * Player scooter: the procedural scooter of the traffic (`motorbike.js`) with a rider, replaced
 * by the vehicle model "scooter" once it loads, so the ego and the traffic share one look.
 * @type {import('./model-config.js').ModelConfig}
 */
export default Object.freeze({
  id: 'scooter',
  kind: 'motorbike',
  glb: null,
  wheelNodes: [],
  wheelRadiusM: 0.265,
  heightM: 1.15,
  color: 0xc0392b,
  procedural: 'scooter',
});
