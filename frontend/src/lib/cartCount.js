export function cartItemCount(cart) {
  if (!Array.isArray(cart?.items)) return 0;
  return cart.items.reduce((total, item) => {
    const quantity = Number(item?.quantity);
    return total + (Number.isFinite(quantity) && quantity > 0 ? quantity : 0);
  }, 0);
}
