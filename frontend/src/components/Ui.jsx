import { LoaderCircle, Sparkles } from 'lucide-react';

export function Spinner({ label = 'Loading' }) {
  return <div className="spinner-wrap" role="status"><LoaderCircle className="spinner" size={20} /> <span>{label}</span></div>;
}

export function Alert({ children, tone = 'error', onDismiss }) {
  if (!children) return null;
  return <div className={`alert alert-${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
    <span>{children}</span>{onDismiss && <button className="alert-dismiss" onClick={onDismiss} aria-label="Dismiss message">×</button>}
  </div>;
}

export function EmptyState({ icon: Icon = Sparkles, title, children, action }) {
  return <div className="empty-state"><span className="empty-icon"><Icon size={22} /></span><h3>{title}</h3>
    {children && <p>{children}</p>}{action}</div>;
}

export function SectionHeading({ eyebrow, title, description, action }) {
  return <div className="section-heading"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>{action}</div>;
}

export function FoodPhoto({ src, alt, className = '' }) {
  return <div className={`food-photo ${className}`}><img src={src} alt={alt} loading="lazy" onError={(event) => { event.currentTarget.style.display = 'none'; }} /></div>;
}
