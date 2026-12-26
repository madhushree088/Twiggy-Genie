import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowRight, Check, LogOut, MapPin, Sparkles, Wallet } from 'lucide-react';
import { useSession } from '../lib/session';
import { explainError } from '../lib/api';
import { Alert, Spinner } from '../components/Ui';
import { Brand } from '../components/Brand';
import { GenieMascot } from '../components/GenieMascot';

const diets = [
  { id: 'veg', label: 'Vegetarian', detail: 'Plant-based meals' },
  { id: 'jain', label: 'Jain', detail: 'Jain-friendly only' },
  { id: 'eggetarian', label: 'Eggetarian', detail: 'Vegetarian + egg' },
  { id: 'nonveg', label: 'Non-vegetarian', detail: 'All food types' },
];
const commonAllergens = ['peanut', 'tree_nut', 'dairy', 'egg', 'gluten', 'soy', 'shellfish'];

export function ProfileSetup() {
  const { user, completeProfile, sessionError, logout } = useSession();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [diet, setDiet] = useState('veg');
  const [allergens, setAllergens] = useState([]);
  const [city, setCity] = useState('');
  const [budget, setBudget] = useState('500');
  const [customAllergen, setCustomAllergen] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const toggleAllergen = (allergen) => setAllergens((current) => current.includes(allergen)
    ? current.filter((item) => item !== allergen) : [...current, allergen]);

  async function submit(event) {
    event.preventDefault();
    setError('');
    const cleanCity = city.trim();
    const amount = Number(budget);
    if (!cleanCity) return setError('Add your city so Genie can find nearby restaurants.');
    if (!Number.isFinite(amount) || amount < 0) return setError('Enter a budget of zero or higher.');
    setSaving(true);
    try {
      await completeProfile({ diet, allergens, city: cleanCity, budget: amount });
      const next = sessionStorage.getItem('twiggy.auth.next') || searchParams.get('next');
      sessionStorage.removeItem('twiggy.auth.next');
      navigate(next?.startsWith('/') && !next.startsWith('//') ? next : '/home', { replace: true });
    } catch (requestError) { setError(explainError(requestError)); }
    finally { setSaving(false); }
  }

  return <div className="welcome-page">
    <div className="welcome-orb welcome-orb-one" /><div className="welcome-orb welcome-orb-two" />
    <header className="welcome-header"><Brand /><div className="setup-session-actions">
      <span className="secure-session"><span className="secure-dot" />Private account</span>
      <button className="setup-logout" type="button" onClick={logout}><LogOut size={17} /> Log out</button>
    </div></header>
    <main className="welcome-grid">
      <section className="welcome-copy">
        <span className="welcome-pill"><Sparkles size={14} />Your AI-powered food ordering companion</span>
        <h1>Good food,<br /><em>good to go.</em></h1>
        <p>{user?.full_name ? `Welcome, ${user.full_name}. ` : ''}Tell Genie what you love and what to avoid. We’ll find food that feels right for you.</p>
        <div className="welcome-points">
          <span><Check size={15} /> Choices that respect your diet</span>
          <span><Check size={15} /> Real menus from your city</span>
          <span><Check size={15} /> You stay in control at checkout</span>
        </div>
        <div className="setup-mascot-scene" aria-hidden="true"><GenieMascot /></div>
      </section>
      <form className="setup-card" onSubmit={submit}>
        <div className="setup-card-heading"><div><span className="eyebrow">Let’s make it yours</span><h2>Set your food profile</h2></div><span className="setup-step">01 <i>/ 01</i></span></div>
        <fieldset className="form-fieldset"><legend>How do you eat?</legend><div className="diet-grid">
          {diets.map((option) => <button type="button" key={option.id} className={`diet-option ${diet === option.id ? 'selected' : ''}`} onClick={() => setDiet(option.id)}>
            <span className={`diet-dot diet-${option.id}`} /> <span className="diet-copy"><b>{option.label}</b><small>{option.detail}</small></span>{diet === option.id && <Check className="diet-check" size={16} />}
          </button>)}
        </div></fieldset>
        <fieldset className="form-fieldset"><legend>Allergies and allergens <small>Choose all that apply</small></legend><div className="allergen-grid">
          {commonAllergens.map((allergen) => <button type="button" key={allergen} className={`allergen-chip ${allergens.includes(allergen) ? 'selected' : ''}`} onClick={() => toggleAllergen(allergen)}>
            {allergens.includes(allergen) && <Check size={13} />}{allergen.replace('_', ' ')}
          </button>)}
        </div><div className="custom-allergen"><input value={customAllergen} onChange={(e) => setCustomAllergen(e.target.value)} placeholder="Add another allergen" aria-label="Add another allergen" onKeyDown={(e) => {
          if (e.key === 'Enter') { e.preventDefault(); const value = customAllergen.trim().toLowerCase(); if (value) { setAllergens((list) => [...new Set([...list, value])]); setCustomAllergen(''); } }
        }} /><button type="button" className="text-button" onClick={() => { const value = customAllergen.trim().toLowerCase(); if (value) { setAllergens((list) => [...new Set([...list, value])]); setCustomAllergen(''); } }}>Add</button></div>
          {allergens.filter((item) => !commonAllergens.includes(item)).length > 0 && <div className="custom-allergen-list">{allergens.filter((item) => !commonAllergens.includes(item)).map((item) => <button type="button" key={item} onClick={() => toggleAllergen(item)}>{item} ×</button>)}</div>}
        </fieldset>
        <div className="setup-row">
          <label className="input-label"><span><MapPin size={15} /> Your city</span><input required value={city} onChange={(e) => setCity(e.target.value)} placeholder="e.g. Pune" autoComplete="address-level2" /></label>
          <label className="input-label"><span><Wallet size={15} /> Budget per order</span><div className="budget-input"><b>₹</b><input type="number" min="0" step="50" value={budget} onChange={(e) => setBudget(e.target.value)} /></div></label>
        </div>
        <Alert>{error || sessionError}</Alert>
        <button className="button button-primary button-wide" disabled={saving}>{saving ? <Spinner label="Saving your profile" /> : <>Let’s explore <ArrowRight size={17} /></>}</button>
        <p className="setup-fineprint">Your preferences are saved to your account and used for personalized discovery.</p>
      </form>
    </main>
  </div>;
}
