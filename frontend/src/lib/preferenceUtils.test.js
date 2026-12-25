import test from 'node:test';
import assert from 'node:assert/strict';
import { parsePreferenceList, preferenceSections } from './preferenceUtils.js';

test('preference editor trims values and removes duplicates case-insensitively', () => {
  assert.deepEqual(parsePreferenceList(' Thai, Italian\nthai,  '), ['Thai', 'Italian']);
});

test('preference summary displays saved values and empty states', () => {
  assert.deepEqual(preferenceSections({
    favorite_cuisines: ['Thai'],
    favorite_dishes: [],
    spice_preference: 'medium',
    food_preferences: ['Less oil'],
  }), [
    { label: 'Favorite cuisines', value: 'Thai' },
    { label: 'Favorite dishes', value: 'None saved' },
    { label: 'Spice preference', value: 'medium' },
    { label: 'Other food preferences', value: 'Less oil' },
  ]);
});
