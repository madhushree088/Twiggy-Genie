export function parsePreferenceList(value) {
  const seen = new Set();
  return value.split(/[,\n]/)
    .map((item) => item.trim())
    .filter((item) => {
      if (!item || seen.has(item.toLowerCase())) return false;
      seen.add(item.toLowerCase());
      return true;
    });
}

export function preferenceSections(profile) {
  const listValue = (values) => values?.length ? values.join(', ') : 'None saved';
  return [
    { label: 'Favorite cuisines', value: listValue(profile.favorite_cuisines) },
    { label: 'Favorite dishes', value: listValue(profile.favorite_dishes) },
    { label: 'Spice preference', value: profile.spice_preference || 'Not set' },
    { label: 'Other food preferences', value: listValue(profile.food_preferences) },
  ];
}
