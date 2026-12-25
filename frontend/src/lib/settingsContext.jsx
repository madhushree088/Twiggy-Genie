import { createContext, useCallback, useContext, useLayoutEffect, useMemo, useState } from 'react';
import { DEFAULT_SETTINGS, normalizeSettings, readSettings, writeSettings } from './settings';

const SettingsContext = createContext(null);

function browserStorage() {
  try {
    return globalThis.localStorage;
  } catch {
    return null;
  }
}

export function SettingsProvider({ children }) {
  const [stored, setStored] = useState(() => readSettings(browserStorage()));
  const updateSetting = useCallback((key, value) => {
    if (!Object.prototype.hasOwnProperty.call(DEFAULT_SETTINGS, key)) {
      setStored((current) => ({ ...current, error: 'That setting is not supported.' }));
      return false;
    }

    const settings = normalizeSettings({ ...stored.settings, [key]: value });
    const error = writeSettings(browserStorage(), settings);
    if (error) {
      setStored((current) => ({ ...current, error }));
      return false;
    }

    setStored({ settings, error: '' });
    return true;
  }, [stored.settings]);

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = stored.settings.theme;
  }, [stored.settings.theme]);

  const value = useMemo(() => ({
    settings: stored.settings,
    settingsError: stored.error,
    updateSetting,
  }), [stored, updateSetting]);

  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings() {
  const value = useContext(SettingsContext);
  if (!value) throw new Error('useSettings must be used inside SettingsProvider');
  return value;
}
