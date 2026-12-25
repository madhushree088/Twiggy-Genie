export const SETTINGS_STORAGE_KEY = 'twiggy.settings.v1';

export const DEFAULT_SETTINGS = Object.freeze({
  theme: 'light',
  voiceEnabled: false,
  language: 'en-IN',
  notificationsEnabled: false,
});

export function normalizeSettings(value) {
  const source = value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  return {
    theme: source.theme === 'dark' ? 'dark' : 'light',
    voiceEnabled: source.voiceEnabled === true,
    language: source.language === 'hi-IN' ? 'hi-IN' : 'en-IN',
    notificationsEnabled: source.notificationsEnabled === true,
  };
}

export function readSettings(storage) {
  if (!storage) {
    return { settings: { ...DEFAULT_SETTINGS }, error: 'Browser storage is unavailable. Settings cannot be saved.' };
  }

  try {
    const stored = storage.getItem(SETTINGS_STORAGE_KEY);
    return {
      settings: stored ? normalizeSettings(JSON.parse(stored)) : { ...DEFAULT_SETTINGS },
      error: '',
    };
  } catch (error) {
    return {
      settings: { ...DEFAULT_SETTINGS },
      error: error instanceof SyntaxError
        ? 'Saved settings could not be read because the stored data is invalid.'
        : 'Saved settings could not be read from browser storage.',
    };
  }
}

export function writeSettings(storage, settings) {
  if (!storage) return 'Browser storage is unavailable. Settings cannot be saved.';

  try {
    storage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(normalizeSettings(settings)));
    return '';
  } catch {
    return 'Settings could not be saved in browser storage.';
  }
}
