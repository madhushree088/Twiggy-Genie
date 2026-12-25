import test from 'node:test';
import assert from 'node:assert/strict';
import { mergeOrderHistory } from './orderHistory.js';

test('server order history refreshes cached orders without duplicate IDs', () => {
  const cached = [
    { order_id: 'cached', status: 'PLACED' },
    { order_id: 'shared', status: 'PLACED', total: 10 },
  ];
  const history = [
    { order_id: 'ai-order', status: 'PLACED', total: 312 },
    { order_id: 'shared', status: 'ACCEPTED', total: 10 },
  ];

  assert.deepEqual(mergeOrderHistory(history, cached), [
    { order_id: 'ai-order', status: 'PLACED', total: 312 },
    { order_id: 'shared', status: 'ACCEPTED', total: 10 },
    { order_id: 'cached', status: 'PLACED' },
  ]);
});
