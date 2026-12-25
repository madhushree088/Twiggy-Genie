import test from 'node:test';
import assert from 'node:assert/strict';
import { formatOrderStatus, hasOrderStatusChanged, isOrderActive, orderProgress, ORDER_LIFECYCLE } from './orderTracking.js';

test('order progress follows the complete simulator lifecycle', () => {
  assert.deepEqual(ORDER_LIFECYCLE.map(orderProgress), [0, 1, 2, 3, 4]);
  assert.equal(orderProgress('DELIVERED'), 4);
  assert.equal(isOrderActive('OUT_FOR_DELIVERY'), true);
  assert.equal(isOrderActive('DELIVERED'), false);
});

test('cancelled orders are terminal and display a readable status', () => {
  assert.equal(isOrderActive('CANCELLED'), false);
  assert.equal(orderProgress('CANCELLED'), -1);
  assert.equal(formatOrderStatus('OUT_FOR_DELIVERY'), 'OUT FOR DELIVERY');
});

test('order notifications only follow actual status changes', () => {
  assert.equal(hasOrderStatusChanged('PLACED', 'ACCEPTED'), true);
  assert.equal(hasOrderStatusChanged('ACCEPTED', 'accepted'), false);
  assert.equal(hasOrderStatusChanged('PLACED', ''), false);
});
