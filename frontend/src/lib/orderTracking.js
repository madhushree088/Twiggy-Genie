export const ORDER_LIFECYCLE = [
  'PLACED',
  'ACCEPTED',
  'PREPARING',
  'OUT_FOR_DELIVERY',
  'DELIVERED',
];

export function isOrderActive(status) {
  return ORDER_LIFECYCLE.includes(String(status || 'PLACED').toUpperCase())
    && String(status || 'PLACED').toUpperCase() !== 'DELIVERED';
}

export function orderProgress(status) {
  return ORDER_LIFECYCLE.indexOf(String(status || 'PLACED').toUpperCase());
}

export function formatOrderStatus(status) {
  return String(status || 'PLACED').replace(/_/g, ' ');
}

export function hasOrderStatusChanged(previousStatus, nextStatus) {
  const next = String(nextStatus || '').trim().toUpperCase();
  return Boolean(next) && next !== String(previousStatus || 'PLACED').toUpperCase();
}
