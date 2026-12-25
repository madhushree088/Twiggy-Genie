import assert from 'node:assert/strict';
import test from 'node:test';
import {
  DEFAULT_SETTINGS,
  SETTINGS_STORAGE_KEY,
  normalizeSettings,
  readSettings,
  writeSettings,
} from './settings.js';

function createStorage(initialValue = null) {
  let value = initialValue;
  return {
    getItem: () => value,
    setItem: (_key, nextValue) => { value = nextValue; },
    storedValue: () => value,
  };
}

test('settings use safe defaults and normalize unsupported values', () => {
  assert.deepEqual(normalizeSettings({ theme: 'neon', language: 'fr-FR', voiceEnabled: 1 }), DEFAULT_SETTINGS);
  assert.deepEqual(readSettings(createStorage()).settings, DEFAULT_SETTINGS);
});

test('settings persist locally and load again after a refresh', () => {
  const storage = createStorage();
  const settings = { theme: 'dark', voiceEnabled: true, language: 'hi-IN', notificationsEnabled: true };

  assert.equal(writeSettings(storage, settings), '');
  assert.equal(SETTINGS_STORAGE_KEY, 'twiggy.settings.v1');
  assert.deepEqual(readSettings(storage), { settings, error: '' });
});

test('settings report malformed data and unavailable storage', () => {
  assert.match(readSettings(createStorage('{')).error, /invalid/i);
  assert.match(readSettings(null).error, /unavailable/i);
  assert.match(writeSettings(null, DEFAULT_SETTINGS), /unavailable/i);
});
