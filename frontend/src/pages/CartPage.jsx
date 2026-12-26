import { useCallback, useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import { ArrowRight, Minus, Plus, ShoppingBag, Trash2 } from 'lucide-react';
import { Alert, EmptyState, FoodPhoto, SectionHeading, Spinner } from '../components/Ui';
import { api, explainError } from '../lib/api';
import { useSession } from '../lib/session';
import { money, photoFor } from '../lib/food';

export function CartPage() {
  const { token } = useSession(); const { cart: shellCart, updateCart } = useOutletContext();
  const [cart, setCart] = useState(shellCart); const [loading, setLoading] = useState(!shellCart); const [error, setError] = useState(''); const [busy, setBusy] = useState('');
  const refresh = useCallback(async () => { try { const next = await api.cart(token); setCart(next); updateCart(next); setError(''); } catch (e) { setError(explainError(e)); } finally { setLoading(false); } }, [token, updateCart]);
  useEffect(() => { refresh(); }, [refresh]);
  async function setQuantity(item, quantity) { setBusy(item.dish_id); try { const next = quantity <= 0 ? await api.removeCartItem(token, item.dish_id) : await api.updateCartItem(token, item.dish_id, quantity); setCart(next); updateCart(next); setError(''); } catch (e) { setError(explainError(e)); } finally { setBusy(''); } }
  if (loading) return <div className="loading-card"><Spinner label="Loading your cart" /></div>;
  return <div className="page-stack cart-page"><SectionHeading eyebrow="Your picks" title="Your cart" description="Take a moment to make sure everything looks right." />
    <Alert>{error}</Alert>
    {!cart?.items?.length ? <EmptyState icon={ShoppingBag} title="Your cart is waiting for something delicious" action={<Link to="/home" className="button button-primary">Explore restaurants <ArrowRight size={16} /></Link>}>Choose a dish from a restaurant menu to get started.</EmptyState> : <div className="cart-layout"><section className="cart-items">{cart.items.map((item) => <article className="cart-item" key={item.dish_id}><div className="cart-item-art"><FoodPhoto src={photoFor(item.dish_id)} alt="" /></div><div className="cart-item-info"><h3>{item.name}</h3><p>{item.restaurant_name}</p><strong>{money(item.unit_price)} each</strong></div><div className="quantity-control"><button disabled={busy === item.dish_id} onClick={() => setQuantity(item, item.quantity - 1)} aria-label={`Decrease ${item.name}`}><Minus size={15} /></button><span>{item.quantity}</span><button disabled={busy === item.dish_id} onClick={() => setQuantity(item, item.quantity + 1)} aria-label={`Increase ${item.name}`}><Plus size={15} /></button></div><div className="cart-item-total"><strong>{money(item.line_total)}</strong><button className="icon-button danger-icon" onClick={() => setQuantity(item, 0)} aria-label={`Remove ${item.name}`}><Trash2 size={16} /></button></div></article>)}</section>
      <aside className="cart-summary"><h2>Summary</h2><SummaryLine label="Subtotal" value={cart.subtotal} /><SummaryLine label="Delivery" value={cart.delivery_charge} /><div className="summary-total"><span>Total</span><strong>{money(cart.total)}</strong></div><p>Delivery and totals are calculated by the backend.</p><Link to="/preview" className="button button-primary button-full">Review order <ArrowRight size={16} /></Link><Link to="/home" className="continue-link">Continue exploring</Link></aside>
    </div>}
  </div>;
}
function SummaryLine({ label, value }) { return <div className="summary-line"><span>{label}</span><span>{money(value)}</span></div>; }
