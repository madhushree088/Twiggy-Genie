import { useEffect, useState } from 'react';
import { Link, useNavigate, useOutletContext } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Clock3, ShieldCheck } from 'lucide-react';
import { Alert, SectionHeading, Spinner } from '../components/Ui';
import { api, explainError } from '../lib/api';
import { money } from '../lib/food';
import { useSession } from '../lib/session';

export function PreviewPage() {
  const { token, profile, rememberOrder } = useSession(); const navigate = useNavigate();
  const { refreshCart } = useOutletContext();
  const [preview, setPreview] = useState(null); const [loading, setLoading] = useState(true); const [error, setError] = useState(''); const [checked, setChecked] = useState(false); const [placing, setPlacing] = useState(false); const [placed, setPlaced] = useState(null);
  useEffect(() => { let active = true; api.previewOrder(token).then((result) => active && setPreview(result)).catch((e) => active && setError(explainError(e))).finally(() => active && setLoading(false)); return () => { active = false; }; }, [token]);
  async function place() { if (!preview?.confirmation_id || (preview.requires_additional_confirmation && !checked) || placing) return; setPlacing(true); setError(''); try { const order = await api.placeOrder(token, preview.confirmation_id, checked); setPlaced(order); rememberOrder(order); await refreshCart(); } catch (e) { setError(explainError(e)); } finally { setPlacing(false); } }
  if (loading) return <div className="loading-card"><Spinner label="Preparing your order preview" /></div>;
  if (placed) return <div className="page-stack"><section className="success-panel"><CheckCircle2 size={42} /><span className="eyebrow">Order placed</span><h1>Thank you. Your order is in.</h1><p>Order ID <strong>{placed.order_id}</strong></p><p>Track its status from My orders.</p><button className="button button-primary" onClick={() => navigate('/orders')}>View order <span aria-hidden="true">→</span></button></section></div>;
  return <div className="page-stack checkout-page"><Link to="/cart" className="back-link"><ArrowLeft size={16} /> Back to cart</Link><SectionHeading eyebrow="One last look" title="Order preview" description="Nothing is placed until you choose to confirm below." />
    <Alert>{error}</Alert>
    {!preview ? <div className="empty-state"><h3>No order preview available</h3><p>Add an item to your cart and try again.</p><Link className="button button-secondary" to="/cart">Return to cart</Link></div> : <div className="checkout-layout"><section className="preview-card"><div className="preview-card-header"><div><h2>Items and totals</h2><p>Review every item before placing your order.</p></div><span className="secure-badge"><ShieldCheck size={15} /> Secure preview</span></div>
      {preview.items?.map((item) => <div className="preview-item" key={item.dish_id}><div><strong>{item.name}</strong><span>{item.restaurant_name} · Qty {item.quantity}</span></div><strong>{money(item.line_total)}</strong></div>)}
      <div className="preview-costs"><SummaryLine label="Subtotal" value={preview.subtotal} /><SummaryLine label="Delivery" value={preview.delivery_charge} /><SummaryLine label="Total" value={preview.total} total /></div>
      <div className="confirmation-id"><span>Confirmation expires</span><strong>{preview.expires_at ? new Date(preview.expires_at).toLocaleString() : 'Time limited'}</strong><small>The server validates this ID, cart, ownership and expiry at placement.</small></div>
      <div className="delivery-info"><strong>Delivery information</strong><span>{formatAddress(profile.delivery_address) || 'No delivery address was provided by the current session API.'}</span></div>
    </section><aside className="confirm-card"><span className="confirm-icon"><CheckCircle2 size={22} /></span><h2>Ready to place it?</h2><p>Pressing the button is your explicit confirmation to submit this order.</p>
      {preview.requires_additional_confirmation && <label className="high-value-check"><input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} /><span>I explicitly confirm this order above ₹2,000.</span></label>}
      <button className="button button-primary button-full" disabled={placing || (preview.requires_additional_confirmation && !checked)} onClick={place}>{placing ? <><Clock3 size={16} /> Placing…</> : 'Confirm and place order'}</button>
      <p className="confirm-note">This preview alone does not place your order.</p></aside></div>}
  </div>;
}
function SummaryLine({ label, value, total }) { return <div className={`summary-line ${total ? 'summary-total' : ''}`}><span>{label}</span><strong>{money(value)}</strong></div>; }
function formatAddress(address) { if (!address || typeof address !== 'object') return ''; return Object.values(address).filter((value) => typeof value === 'string' && value.trim()).join(', '); }
