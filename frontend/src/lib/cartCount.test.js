import test from 'node:test';
import assert from 'node:assert/strict';
import { cartItemCount } from './cartCount.js';

test('cart item count sums quantities rather than counting cart lines', () => {
  assert.equal(cartItemCount({
    items: [{ quantity: 2 }, { quantity: 4 }, { quantity: 1 }],
  }), 7);
});

test('cart item count is zero for a missing or empty cart', () => {
  assert.equal(cartItemCount(null), 0);
  assert.equal(cartItemCount({ items: [] }), 0);
});
