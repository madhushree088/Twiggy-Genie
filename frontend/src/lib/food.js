export const restaurantPhotos = [
  'https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=1000&q=82',
  'https://images.unsplash.com/photo-1552566626-52f8b828add9?auto=format&fit=crop&w=1000&q=82',
  'https://images.unsplash.com/photo-1514933651103-005eec06c04b?auto=format&fit=crop&w=1000&q=82',
  'https://images.unsplash.com/photo-1559339352-11d035aa65de?auto=format&fit=crop&w=1000&q=82',
];

export const dishPhotos = [
  'https://images.unsplash.com/photo-1563379091339-03246963d96c?auto=format&fit=crop&w=900&q=82',
  'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=900&q=82',
  'https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?auto=format&fit=crop&w=900&q=82',
  'https://images.unsplash.com/photo-1547592180-85f173990554?auto=format&fit=crop&w=900&q=82',
  'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=900&q=82',
];

export function photoFor(value, collection = restaurantPhotos) {
  const hash = [...String(value)].reduce((total, character) => total + character.charCodeAt(0), 0);
  return collection[hash % collection.length];
}

export function isDishAllowed(dish, profile) {
  const diet = profile?.diet || 'veg';
  if (diet === 'veg' && dish.veg_type !== 'veg') return false;
  if (diet === 'jain' && (dish.veg_type !== 'veg' || !dish.jain_friendly)) return false;
  if (diet === 'eggetarian' && dish.veg_type === 'nonveg') return false;
  const allergies = new Set((profile?.allergens || []).map((value) => value.toLowerCase()));
  return !(dish.allergens || []).some((value) => allergies.has(value.toLowerCase()));
}

export function allowedRecommendationDishes(dishes, profile) {
  return (dishes || []).filter((dish) => isDishAllowed(dish, profile));
}

export function money(value) {
  return new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(value || 0);
}

export function prettyAllergen(value) {
  return String(value).replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}
