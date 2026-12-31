import test from 'node:test';
import assert from 'node:assert/strict';
import {ticks} from './line-chart.js';

test('the scale has round numbers inside the chart', () => {
  assert.deepEqual(ticks(79.5, 84.5), [80, 82, 84]); assert.deepEqual(ticks(0.1, 0.52), [0.2, 0.4]); assert.deepEqual(ticks(-1, 1), [-1, 0, 1]);
});
