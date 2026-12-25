import { useState } from 'react';
import { Bell, Languages, Moon, Settings, ShieldCheck, Sun, Volume2 } from 'lucide-react';
import { Alert, SectionHeading } from '../components/Ui';
import { useSettings } from '../lib/settingsContext';

export function SettingsPage() {
  const { settings, settingsError, updateSetting } = useSettings();
  const [notice, setNotice] = useState('');
  const [requestingNotifications, setRequestingNotifications] = useState(false);

  function save(key, value) {
    setNotice('');
    if (!updateSetting(key, value)) {
      setNotice('This change could not be saved. Check browser storage and try again.');
      return false;
    }
    setNotice('Saved in this browser.');
    return true;
  }

  async function changeNotifications(enabled) {
    setNotice('');
    if (enabled) {
      if (typeof window.Notification === 'undefined') {
        setNotice('Browser notifications are not supported here.');
        return;
      }

      setRequestingNotifications(true);
      setNotice('Waiting for browser notification permission…');
      let permission;
      try {
        permission = await window.Notification.requestPermission();
      } catch {
        setRequestingNotifications(false);
        setNotice('Browser notification permission could not be requested.');
        return;
      }
      setRequestingNotifications(false);

      if (permission !== 'granted') {
        setNotice('Allow browser notifications to receive order status updates.');
        return;
      }
    }

    save('notificationsEnabled', enabled);
  }

  const notificationPermission = typeof window.Notification === 'undefined'
    ? 'Not supported'
    : window.Notification.permission;

  return <div className="page-stack settings-page">
    <SectionHeading eyebrow="Make it yours" title="Settings & About" description="Manage preferences saved on this browser." />
    <Alert>{settingsError}</Alert>
    <Alert tone="success">{notice}</Alert>

    <div className="settings-grid">
      <section className="settings-card">
        <div className="settings-card-heading"><span><Sun size={18} /></span><div><h2>Appearance</h2><p>Choose a theme for every page.</p></div></div>
        <fieldset className="theme-options">
          <legend>Color theme</legend>
          <label className={settings.theme === 'light' ? 'is-selected' : ''}>
            <input type="radio" name="theme" value="light" checked={settings.theme === 'light'} onChange={() => save('theme', 'light')} />
            <Sun size={17} /><span>Light</span>
          </label>
          <label className={settings.theme === 'dark' ? 'is-selected' : ''}>
            <input type="radio" name="theme" value="dark" checked={settings.theme === 'dark'} onChange={() => save('theme', 'dark')} />
            <Moon size={17} /><span>Dark</span>
          </label>
        </fieldset>
      </section>

      <section className="settings-card">
        <div className="settings-card-heading"><span><Languages size={18} /></span><div><h2>Language</h2><p>Set the language used for voice input.</p></div></div>
        <label className="settings-select-label" htmlFor="voice-language">Voice input language</label>
        <select id="voice-language" value={settings.language} onChange={(event) => save('language', event.target.value)}>
          <option value="en-IN">English (India)</option>
          <option value="hi-IN">Hindi / Hinglish (India)</option>
        </select>
        <p className="settings-help">The interface remains in English. Genie’s spoken replies follow the response language.</p>
      </section>

      <section className="settings-card">
        <div className="settings-card-heading"><span><Volume2 size={18} /></span><div><h2>Voice assistant</h2><p>Choose whether Genie speaks replies aloud.</p></div></div>
        <label className="settings-toggle">
          <span><strong>Voice replies</strong><small>Speech replies are played when supported by your browser.</small></span>
          <input type="checkbox" checked={settings.voiceEnabled} onChange={(event) => save('voiceEnabled', event.target.checked)} />
          <span className="settings-toggle-track" aria-hidden="true"><i /></span>
        </label>
      </section>

      <section className="settings-card">
        <div className="settings-card-heading"><span><Bell size={18} /></span><div><h2>Notifications</h2><p>Get browser alerts for live order status changes.</p></div></div>
        <label className="settings-toggle">
          <span><strong>Order updates</strong><small>Alerts appear while My Orders is open and connected.</small></span>
          <input type="checkbox" checked={settings.notificationsEnabled} disabled={requestingNotifications} onChange={(event) => changeNotifications(event.target.checked)} />
          <span className="settings-toggle-track" aria-hidden="true"><i /></span>
        </label>
        <p className="settings-help">Browser permission: {notificationPermission}.</p>
      </section>

      <section className="settings-about-card">
        <div className="settings-about-icon"><Settings size={20} /></div>
        <div><span className="eyebrow">About Twiggy Genie</span><h2>Thoughtful food, with a little magic.</h2>
          <p>Discover restaurant menus, make choices around your preferences, and follow simulator order updates.</p>
          <p className="settings-storage-note"><ShieldCheck size={15} /> Preferences stay in this browser and are not synced to your account.</p>
        </div>
      </section>
    </div>
  </div>;
}
