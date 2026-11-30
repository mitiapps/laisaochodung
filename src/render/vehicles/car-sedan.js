import { CAR_WHEELS } from './model-config.js';

/**
 * Player car: the vehicle model "sedan", painted in `color`; a generated box car until it loads.
 * @type {import('./model-config.js').ModelConfig}
 */
export default Object.freeze({
  id: 'car-sedan',
  kind: 'car',
  glb: 'models/vehicles/sedan.glb',
  wheelNodes: [...CAR_WHEELS],
  wheelRadiusM: 0.31,
  heightM: 1.47,
  color: 0x2f6fb0,
});
