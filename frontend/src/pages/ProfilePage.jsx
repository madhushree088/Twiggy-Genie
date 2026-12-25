import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, LogOut, MapPin, ShieldCheck, UserRound } from 'lucide-react';
import { Alert } from '../components/Ui';
import { useSession } from '../lib/session';
import { parsePreferenceList, preferenceSections } from '../lib/preferenceUtils';

function preferenceForm(profile) {
  return {
    favorite_cuisines: (profile.favorite_cuisines || []).join(', '),
    favorite_dishes: (profile.favorite_dishes || []).join(', '),
    spice_preference: profile.spice_preference || '',
    food_preferences: (profile.food_preferences || []).join(', '),
  };
}

export function ProfilePage() {
  const { user, profile, logout, savePreferences } = useSession();
  const [form, setForm] = useState(() => preferenceForm(profile));
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => setForm(preferenceForm(profile)), [profile]);

  async function submit(event) {
    event.preventDefault();
    setError('');
    setSaving(true);
    try {
      await savePreferences({
        favorite_cuisines: parsePreferenceList(form.favorite_cuisines),
        favorite_dishes: parsePreferenceList(form.favorite_dishes),
        spice_preference: form.spice_preference || null,
        food_preferences: parsePreferenceList(form.food_preferences),
      });
    } catch (requestError) {
      setError(requestError.message || 'Could not save your preferences.');
    } finally {
      setSaving(false);
    }
  }

  return <div className="page-stack profile-page">
    <header className="profile-hero">
      <div className="profile-avatar"><UserRound size={28} /></div>
      <span className="eyebrow">Your Twiggy profile</span>
      <h1>{user?.full_name ? `${user.full_name}’s food profile` : 'Preferences that travel with you.'}</h1>
      <p>Genie uses your profile for restaurant discovery and dietary checks.</p>
    </header>
    <div className="profile-overview">
      <section className="profile-card">
        <h2>Food profile</h2>
        <ProfileRow label="Name" value={user?.full_name} />
        <ProfileRow label="Email" value={user?.email} />
        <ProfileRow label="Diet" value={profile.diet} />
        <ProfileRow label="Allergens" value={profile.allergens?.length ? profile.allergens.join(', ') : 'None listed'} />
        <ProfileRow label="City" value={profile.city} icon={<MapPin size={16} />} />
        <ProfileRow label="Budget" value={`₹${Number(profile.budget).toLocaleString('en-IN')}`} />
        <ProfileRow label="Delivery address" value={formatAddress(profile.delivery_address) || 'Not provided'} icon={<MapPin size={16} />} />
      </section>
      <section className="profile-card">
        <h2>Saved preference memory</h2>
        {preferenceSections(profile).map(({ label, value }) => <ProfileRow key={label} label={label} value={value} />)}
        <p className="preference-note">Genie may use these as soft suggestions. They never change your diet or allergen restrictions.</p>
      </section>
    </div>
    <form className="profile-card preference-edit-form" onSubmit={submit}>
      <h2>Update food preferences</h2>
      <label>
        <span>Favorite cuisines</span>
        <input value={form.favorite_cuisines} onChange={(event) => setForm({ ...form, favorite_cuisines: event.target.value })} placeholder="e.g. Thai, Italian" />
      </label>
      <label>
        <span>Favorite dishes</span>
        <input value={form.favorite_dishes} onChange={(event) => setForm({ ...form, favorite_dishes: event.target.value })} placeholder="e.g. ramen, dosa" />
      </label>
      <label>
        <span>Spice preference</span>
        <select value={form.spice_preference} onChange={(event) => setForm({ ...form, spice_preference: event.target.value })}>
          <option value="">Not set</option>
          <option value="mild">Mild</option>
          <option value="medium">Medium</option>
          <option value="spicy">Spicy</option>
        </select>
      </label>
      <label>
        <span>Other food preferences</span>
        <input value={form.food_preferences} onChange={(event) => setForm({ ...form, food_preferences: event.target.value })} placeholder="e.g. less oil, extra crispy" />
      </label>
      <p className="preference-input-hint">Separate multiple entries with commas. You can change or clear these at any time.</p>
      <Alert>{error}</Alert>
      <button className="button button-primary" type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save preferences'}</button>
    </form>
    <div className="notice-card"><ShieldCheck size={18} /><p>Diet and allergy preferences are enforced by the backend when items are added. Saved food preferences are only personalization hints.</p></div>
    <Link className="button button-primary profile-explore" to="/home">Let’s explore <ArrowRight size={18} /></Link>
    <button className="button button-secondary logout-button" onClick={logout}><LogOut size={16} /> Log out</button>
  </div>;
}

function ProfileRow({ label, value, icon }) {
  return <div className="profile-row"><span>{label}</span><strong>{icon}{value || 'Not provided'}</strong></div>;
}

function formatAddress(address) {
  if (typeof address === 'string') return address.trim();
  if (!address || typeof address !== 'object') return '';
  return Object.values(address).filter((value) => typeof value === 'string' && value.trim()).join(', ');
}
