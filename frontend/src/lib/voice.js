const HINDI_WORDS = new Set([
  'aap', 'acha', 'haan', 'hai', 'hain', 'kar', 'karo', 'karna', 'chahiye',
  'dikhao', 'mujhe', 'mera', 'meri', 'nahi', 'nahin', 'theek',
]);

export function createSpeechRecognition(language, callbacks = {}, host = globalThis) {
  const Recognition = host.SpeechRecognition || host.webkitSpeechRecognition;
  if (!Recognition) return null;

  const recognition = new Recognition();
  recognition.lang = language;
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.onstart = callbacks.onStart || null;
  recognition.onresult = (event) => {
    const transcript = Array.from(event.results || [])
      .map((result) => result?.[0]?.transcript || '')
      .join('')
      .trim();
    if (transcript) callbacks.onTranscript?.(transcript);
  };
  recognition.onerror = (event) => callbacks.onError?.(event?.error || 'unknown');
  recognition.onend = callbacks.onEnd || null;
  return recognition;
}

export function getSpeechSynthesis(host = globalThis) {
  const synthesis = host.speechSynthesis;
  return typeof host.SpeechSynthesisUtterance === 'function'
    && typeof synthesis?.speak === 'function'
    ? synthesis
    : null;
}

export function speechLanguage(text) {
  if (/[\u0900-\u097f]/.test(text)) return 'hi-IN';
  const words = (text.toLowerCase().match(/[a-z]+/g) || []);
  return words.some((word) => HINDI_WORDS.has(word)) ? 'hi-IN' : 'en-IN';
}

export function selectSpeechVoice(text, voices) {
  if (!voices?.length) return null;
  const language = speechLanguage(text).toLowerCase();
  const base = language.split('-')[0];
  return voices.find((voice) => voice.lang?.toLowerCase() === language)
    || voices.find((voice) => voice.lang?.toLowerCase().startsWith(`${base}-`))
    || voices.find((voice) => voice.lang?.toLowerCase().startsWith(base))
    || voices.find((voice) => voice.lang?.toLowerCase().startsWith('en-'))
    || voices.find((voice) => voice.lang?.toLowerCase().startsWith('en'))
    || voices[0];
}
