export function mergeOrderHistory(history, cachedOrders) {
  const cachedById = new Map(cachedOrders.map((order) => [order.order_id, order]));
  const historyIds = new Set();
  const merged = [];

  history.forEach((order) => {
    if (historyIds.has(order.order_id)) return;
    historyIds.add(order.order_id);
    merged.push({ ...cachedById.get(order.order_id), ...order });
  });

  cachedOrders.forEach((order) => {
    if (!historyIds.has(order.order_id)) {
      historyIds.add(order.order_id);
      merged.push(order);
    }
  });

  return merged;
}
