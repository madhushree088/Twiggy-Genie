import test from 'node:test';
import assert from 'node:assert/strict';
import { canEditGroupItem, invitationTokenFromInput } from './groupOrderUtils.js';

test('only the owner can edit a group item while the order is open', () => {
  const item = { user_id: 'participant-1' };
  assert.equal(canEditGroupItem(item, 'participant-1', 'open'), true);
  assert.equal(canEditGroupItem(item, 'participant-2', 'open'), false);
  assert.equal(canEditGroupItem(item, 'participant-1', 'submitted'), false);
});

test('join accepts either a raw invitation token or a group link', () => {
  assert.equal(invitationTokenFromInput('token-value'), 'token-value');
  assert.equal(invitationTokenFromInput('https://twiggy.test/group/secret-value'), 'secret-value');
});
