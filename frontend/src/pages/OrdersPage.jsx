import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, Check, ClipboardList, XCircle } from 'lucide-react';
import { Alert, EmptyState, SectionHeading, Spinner } from '../components/Ui';
import { api, explainError } from '../lib/api';
import { useSession } from '../lib/session';
import { useSettings } from '../lib/settingsContext';
import { formatOrderStatus, hasOrderStatusChanged, isOrderActive, orderProgress, ORDER_LIFECYCLE } from '../lib/orderTracking';

function formatTimestamp(value) {
  if (!value) return null;
  const timestamp = new Date(value);
  return Number.isNaN(timestamp.getTime()) ? value : timestamp.toLocaleString();
}

function OrderTimeline({ order }) {
  const status = String(order.status || 'PLACED').toUpperCase();
  if (status === 'CANCELLED') {
    return <p className="order-cancelled" role="status">This order was cancelled.</p>;
  }

  const current = orderProgress(status);
  return <ol className="order-timeline" aria-label="Order progress" aria-live="polite">
    {ORDER_LIFECYCLE.map((step, index) => {
      const state = index < current ? 'complete' : index === current ? 'current' : 'upcoming';
      return <li key={step} className={`order-timeline-step ${state}`} aria-current={state === 'current' ? 'step' : undefined}>
        <span className="order-timeline-marker">{state === 'complete' ? <Check size={13} /> : index + 1}</span>
        <span>{formatOrderStatus(step)}</span>
      </li>;
    })}
  </ol>;
}

export function OrdersPage() {
  const { token, orders, rememberOrder, refreshOrders } = useSession();
  const { settings } = useSettings();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [loadingOrders, setLoadingOrders] = useState(true);
  const observedStatuses = useRef(new Map());
  const activeOrderIds = orders
    .filter((order) => isOrderActive(order.status))
    .map((order) => order.order_id)
    .sort()
    .join('|');

  useEffect(() => {
    let live = true;
    setLoadingOrders(true);
    setError('');
    refreshOrders()
      .catch((requestError) => {
        if (live) setError(explainError(requestError));
      })
      .finally(() => {
        if (live) setLoadingOrders(false);
      });
    return () => { live = false; };
  }, [refreshOrders]);

  useEffect(() => {
    if (!activeOrderIds) return undefined;
    const controllers = activeOrderIds.split('|').map((orderId) => {
      const controller = new AbortController();
      const order = orders.find((item) => item.order_id === orderId);
      api.trackOrderStream(token, orderId, (event) => {
        if (event.type !== 'status') return;
        const nextOrder = { ...order, ...event };
        rememberOrder(nextOrder);
        const nextStatus = event.status;
        const currentStatus = observedStatuses.current.get(orderId) || order.status;
        const changed = hasOrderStatusChanged(currentStatus, nextStatus);
        if (nextStatus) observedStatuses.current.set(orderId, nextStatus);
        if (
          settings.notificationsEnabled
          && changed
          && typeof window.Notification !== 'undefined'
          && window.Notification.permission === 'granted'
        ) {
          try {
            new window.Notification(`Order ${order.order_id} update`, {
              body: `Your order is ${formatOrderStatus(nextStatus)}.`,
            });
          } catch {
            setError('Your order status updated, but the browser notification could not be shown.');
          }
        }
      }, controller.signal).catch((streamError) => {
        if (streamError.name !== 'AbortError') setError(explainError(streamError));
      });
      return controller;
    });
    return () => controllers.forEach((controller) => controller.abort());
  }, [token, activeOrderIds, rememberOrder, settings.notificationsEnabled]);

  async function cancel(order) {
    if (!window.confirm(`Cancel order ${order.order_id}?`)) return;
    setBusy(order.order_id);
    setError('');
    try {
      const result = await api.cancelOrder(token, order.order_id);
      rememberOrder({ ...order, ...result });
    } catch (requestError) {
      setError(explainError(requestError));
    } finally {
      setBusy('');
    }
  }

  return <div className="page-stack">
    <SectionHeading eyebrow="At a glance" title="My orders" description="Your order history and live status updates." />
    <Alert>{error}</Alert>
    <div className="notice-card"><Activity size={18} /><p>Order progress updates live from the simulator. It provides status tracking only, with no delivery estimate, GPS, or real-time driver location.</p></div>
    {loadingOrders && !orders.length
      ? <div className="loading-card"><Spinner label="Loading your order history" /></div>
      : !orders.length && error
        ? <div className="empty-state"><h2>Order history is unavailable</h2><p>Try opening My Orders again when the backend is reachable.</p></div>
        : !orders.length
          ? <EmptyState icon={ClipboardList} title="No orders yet" action={<Link to="/home" className="button button-primary">Find something delicious</Link>}>Your placed orders will appear here.</EmptyState>
      : <div className="orders-list">{orders.map((order) => {
        const status = String(order.status || 'PLACED').toUpperCase();
        const isActive = isOrderActive(status);
        const placedAt = formatTimestamp(order.created_at);
        const updatedAt = formatTimestamp(order.updated_at);
        return <article className="order-card" key={order.order_id}>
          <div className="order-card-top">
            <div><span className="eyebrow">Order</span><h2>{order.order_id}</h2></div>
            <div className="order-status-group">
              <span className={`status-pill status-${status.toLowerCase()}`} aria-live="polite">{formatOrderStatus(status)}</span>
              {isActive && <span className="order-live-indicator"><i />Live</span>}
            </div>
          </div>
          <div className="order-card-meta">
            <span>{order.items?.reduce((count, item) => count + item.quantity, 0) || '—'} items</span>
            <strong>{order.total != null ? `₹${Number(order.total).toFixed(2)}` : 'Total shown in preview'}</strong>
          </div>
          <OrderTimeline order={order} />
          {(placedAt || updatedAt) && <div className="order-timestamps">
            {placedAt && <span>Placed {placedAt}</span>}
            {updatedAt && <span>Last status update {updatedAt}</span>}
          </div>}
          {order.items?.length > 0 && <ul className="order-item-list">
            {order.items.map((item) => <li key={item.dish_id}>
              <span>{item.quantity} × {item.name}</span>
              <strong>₹{Number(item.line_total).toFixed(2)}</strong>
            </li>)}
          </ul>}
          {['PLACED', 'ACCEPTED'].includes(status) && <div className="order-actions">
            <button disabled={busy === order.order_id} className="button button-quiet-danger" onClick={() => cancel(order)}>
              <XCircle size={15} />{busy === order.order_id ? 'Cancelling…' : 'Cancel order'}
            </button>
          </div>}
        </article>;
      })}</div>}
    {!!orders.length && <p className="data-note">Order history is retrieved securely from your account.</p>}
  </div>;
}
