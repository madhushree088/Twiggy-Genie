import test from 'node:test';
import assert from 'node:assert/strict';
import { allowedRecommendationDishes } from './food.js';

const dishes = [
  { id: 'safe', veg_type: 'veg', jain_friendly: true, allergens: [] },
  { id: 'not-jain', veg_type: 'veg', jain_friendly: false, allergens: [] },
  { id: 'allergy', veg_type: 'veg', jain_friendly: true, allergens: ['peanut'] },
];

test('time recommendations respect Jain and allergen preferences in the chat', () => {
  assert.deepEqual(allowedRecommendationDishes(dishes, { diet: 'jain', allergens: ['Peanut'] }), [dishes[0]]);
});

test('time recommendations return no fabricated items when the catalog has none', () => {
  assert.deepEqual(allowedRecommendationDishes([], { diet: 'veg', allergens: [] }), []);
});
