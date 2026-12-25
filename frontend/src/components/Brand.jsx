import { Sparkles, Utensils } from 'lucide-react';

export function Brand({ compact = false }) {
  return (
    <div className={`brand-lockup${compact ? ' brand-lockup-compact' : ''}`} aria-label="Twiggy Genie">
      <span className="brand-mark" aria-hidden="true"><Utensils size={20} strokeWidth={2.3} /><Sparkles className="brand-sparkle" size={11} /></span>
      {!compact && <span className="brand-copy">
        <span className="brand-wordmark">twiggy<span>genie</span></span>
        <span className="brand-tagline">A little magic, every meal</span>
      </span>}
    </div>
  );
}
