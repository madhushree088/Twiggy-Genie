export function canEditGroupItem(item, userId, status) {
  return status === 'open' && item?.user_id === userId;
}

export function invitationTokenFromInput(value, origin = globalThis.location?.origin || 'http://localhost') {
  const raw = String(value || '').trim();
  if (!raw.includes('/group/')) return raw;
  try {
    return new URL(raw, origin).pathname.split('/').filter(Boolean).at(-1) || '';
  } catch {
    return raw;
  }
}
