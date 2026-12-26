import { useEffect, useRef, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import { ArrowRight, Bot, Clock3, Mic, MicOff, MoreVertical, Plus, RotateCcw, Send, ShieldCheck, Square, Volume2, VolumeX } from 'lucide-react';
import { Alert, Spinner } from '../components/Ui';
import { api, explainError } from '../lib/api';
import { useSession } from '../lib/session';
import { useSettings } from '../lib/settingsContext';
import { createSpeechRecognition, getSpeechSynthesis, selectSpeechVoice, speechLanguage } from '../lib/voice';
import { allowedRecommendationDishes, money } from '../lib/food';

const starters = ['Find a cozy vegetarian dinner nearby', 'Show me something mild and filling', 'What can I order without peanuts?'];
export function ChatPage() {
  const { token, threadId, profile, syncPreferenceMemory } = useSession();
  const { refreshCart } = useOutletContext();
  const { settings, updateSetting } = useSettings();
  const historyKey = `twiggy.chat.${threadId}`;
  const voiceLanguage = settings.language;
  const voiceEnabled = settings.voiceEnabled;
  const [messages, setMessages] = useState(() => { try { return JSON.parse(sessionStorage.getItem(historyKey) || '[]'); } catch { return []; } }); const [input, setInput] = useState(''); const [busy, setBusy] = useState(false); const [error, setError] = useState(''); const [trace, setTrace] = useState([]); const [activity, setActivity] = useState(''); const [listening, setListening] = useState(false); const [speaking, setSpeaking] = useState(false); const [voiceStatus, setVoiceStatus] = useState(''); const [voiceMenuOpen, setVoiceMenuOpen] = useState(false); const recognitionRef = useRef(null); const voiceEnabledRef = useRef(settings.voiceEnabled); const endRef = useRef(null); const voiceMenuRef = useRef(null); const voiceMenuButtonRef = useRef(null);
  const [recommendations, setRecommendations] = useState(null); const [recommendationError, setRecommendationError] = useState(''); const [addingDish, setAddingDish] = useState(''); const [cartMessage, setCartMessage] = useState('');
  useEffect(() => {
    let active = true;
    api.timeRecommendations(token).then((result) => { if (active) setRecommendations(result); })
      .catch((requestError) => { if (active) setRecommendationError(explainError(requestError)); });
    return () => { active = false; };
  }, [token, profile.city, profile.diet, profile.allergens]);
  useEffect(() => { sessionStorage.setItem(historyKey, JSON.stringify(messages)); }, [historyKey, messages]);
  useEffect(() => {
    if (messages.length === 0 && !busy && trace.length === 0) return;
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, busy, activity, trace]);
  useEffect(() => () => {
    recognitionRef.current?.abort();
    getSpeechSynthesis()?.cancel();
  }, []);
  useEffect(() => {
    if (!voiceMenuOpen) return undefined;
    function dismissMenu(event) {
      if (event.type === 'keydown' && event.key === 'Escape') {
        setVoiceMenuOpen(false);
        voiceMenuButtonRef.current?.focus();
      } else if (event.type === 'pointerdown' && !voiceMenuRef.current?.contains(event.target)) {
        setVoiceMenuOpen(false);
      }
    }
    document.addEventListener('pointerdown', dismissMenu);
    document.addEventListener('keydown', dismissMenu);
    return () => {
      document.removeEventListener('pointerdown', dismissMenu);
      document.removeEventListener('keydown', dismissMenu);
    };
  }, [voiceMenuOpen]);
  function toggleListening() {
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
      setListening(false);
      return;
    }
    const recognition = createSpeechRecognition(voiceLanguage, {
      onStart: () => { setListening(true); setVoiceStatus('Listening… speak now.'); },
      onTranscript: (transcript) => {
        setInput(transcript);
        setVoiceStatus('Transcript ready. Review or edit it before sending.');
      },
      onError: (code) => {
        setListening(false);
        recognitionRef.current = null;
        setVoiceStatus(recognitionErrorMessage(code));
      },
      onEnd: () => { setListening(false); recognitionRef.current = null; },
    });
    if (!recognition) {
      setVoiceStatus('Voice input is not supported in this browser. You can still type your message.');
      return;
    }
    recognitionRef.current = recognition;
    setVoiceStatus('Starting microphone…');
    try {
      recognition.start();
    } catch {
      recognitionRef.current = null;
      setListening(false);
      setVoiceStatus('Could not start voice input. Check microphone access and try again.');
    }
  }
  function stopSpeaking() {
    getSpeechSynthesis()?.cancel();
    setSpeaking(false);
  }
  function toggleVoiceOutput() {
    const enabled = !settings.voiceEnabled;
    if (enabled && !getSpeechSynthesis()) {
      setVoiceStatus('Speech output is not supported in this browser. Replies will remain visible as text.');
      return;
    }
    if (!updateSetting('voiceEnabled', enabled)) {
      setVoiceStatus('Voice reply preference could not be saved in this browser.');
      return;
    }
    voiceEnabledRef.current = enabled;
    if (!enabled) {
      stopSpeaking();
      setVoiceStatus('Voice replies are off.');
    } else {
      setVoiceStatus('Voice replies are on.');
    }
  }
  function updateVoiceLanguage(language) {
    setVoiceStatus(updateSetting('language', language)
      ? 'Voice input language saved.'
      : 'Voice input language could not be saved in this browser.');
    setVoiceMenuOpen(false);
  }
  function speakFinalResponse(text) {
    if (!voiceEnabledRef.current || !text.trim()) return;
    const synthesis = getSpeechSynthesis();
    if (!synthesis) {
      setVoiceStatus('Speech output is unavailable. The reply is still shown as text.');
      return;
    }
    const utterance = new globalThis.SpeechSynthesisUtterance(text);
    utterance.lang = speechLanguage(text);
    const voices = typeof synthesis.getVoices === 'function' ? synthesis.getVoices() : [];
    utterance.voice = selectSpeechVoice(text, voices);
    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => {
      setSpeaking(false);
      setVoiceStatus('Genie could not speak this reply. The text is still available above.');
    };
    synthesis.cancel();
    synthesis.speak(utterance);
  }
  async function send(text = input) {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
      setListening(false);
    }
    stopSpeaking();
    setInput('');
    setError('');
    setTrace([]);
    setActivity('Connecting to Genie…');
    setMessages((items) => [...items, { role: 'user', text: trimmed }]);
    setBusy(true);
    try {
      const result = await api.chatStream(token, trimmed, threadId, (event) => {
        if (event.preferences) syncPreferenceMemory(event.preferences);
        if (event.type === 'activity') {
          setTrace(event.tool_trace || []);
          setActivity(describeActivity(event));
        }
      });
      const response = result.response || 'I could not complete that request.';
      const cartChanged = (result.tool_trace || []).some((item) =>
        item.executed && item.success && ['add_to_cart', 'place_order'].includes(item.name));
      if (cartChanged) await refreshCart();
      setMessages((items) => [...items, { role: 'assistant', text: response }]);
      setTrace(result.tool_trace || []);
      speakFinalResponse(response);
    } catch (requestError) {
      setError(explainError(requestError));
    } finally {
      setActivity('');
      setBusy(false);
    }
  }
  async function addRecommendedDish(dish) {
    setAddingDish(dish.id);
    setRecommendationError('');
    setCartMessage('');
    try {
      await api.addCartItem(token, dish.id, 1);
      await refreshCart();
      setCartMessage(`${dish.name} added to your cart.`);
    } catch (requestError) {
      setRecommendationError(explainError(requestError));
    } finally {
      setAddingDish('');
    }
  }
  return <div className="chat-page">
    <header className="chat-header">
      <div className="chat-identity">
        <h1>Twiggy Genie</h1>
        <p>Ask Genie · Ready to help in {profile.city}</p>
      </div>
      <div className="chat-header-actions">
        <span className="chat-safe"><ShieldCheck size={16} /> Diet aware</span>
        <button
          className="icon-button chat-reset"
          type="button"
          onClick={() => { setMessages([]); sessionStorage.removeItem(historyKey); }}
          aria-label="Clear visible conversation"
          title="Clear conversation"
        >
          <RotateCcw size={16} />
        </button>
      </div>
    </header>

    <section className="chat-window" aria-label="Conversation with Twiggy Genie" aria-live="polite">
      {messages.length === 0 && <div className="chat-welcome">
        <span className="chat-welcome-kicker">A little inspiration for {profile.city}</span>
        <h2>Hi there. What are you craving?</h2>
        <p>I can find dishes, help with your cart, and guide you through an order preview.</p>
        {recommendations && <p className="chat-time-greeting" role="status">{recommendations.message}</p>}
        {!recommendations && recommendationError && <p className="chat-time-greeting" role="status">{recommendationError}</p>}
        <div className="chat-suggestions">
          {starters.map((item) => <button key={item} onClick={() => send(item)} disabled={busy}>
            <span>{item}</span>
          </button>)}
        </div>
      </div>}

      {messages.map((message, index) => <div className={`chat-message ${message.role}`} key={`${index}-${message.role}`}>
        <div className="message-bubble">
          <span className="message-sender">{message.role === 'assistant' ? 'Twiggy Genie' : 'You'}</span>
          <p>{message.text}</p>
          {message.role === 'assistant' && /preview|confirm/i.test(message.text) && <p className="message-next-link"><Link to="/cart">Review cart <ArrowRight size={13} /></Link></p>}
        </div>
      </div>)}

      {recommendations && <section className="chat-time-recommendations" aria-label={`${recommendations.slot} recommendations`}>
        <div className="chat-time-heading"><div><span className="chat-welcome-kicker">Picked for now</span><h2>{recommendations.slot[0].toUpperCase() + recommendations.slot.slice(1)} ideas</h2></div><span><Clock3 size={14} /> India time</span></div>
        {allowedRecommendationDishes(recommendations.dishes, profile).length ? <div className="chat-time-dishes">{allowedRecommendationDishes(recommendations.dishes, profile).map((dish) => <article className="chat-time-dish" key={dish.id}>
          <div><strong>{dish.name}</strong><span>{dish.restaurant_name} · {money(dish.price)}</span>
            <small>{dish.jain_friendly ? 'Jain friendly' : dish.veg_type} · {dish.allergens.length ? `Contains ${dish.allergens.join(', ')}` : 'No listed allergens'}</small>
          </div>
          <button type="button" className="button button-secondary" disabled={Boolean(addingDish)} onClick={() => addRecommendedDish(dish)} aria-label={`Add ${dish.name} to cart`}>
            {addingDish === dish.id ? <Clock3 size={15} /> : <Plus size={15} />}{addingDish === dish.id ? 'Adding' : 'Add'}
          </button>
        </article>)}</div> : <p className="chat-time-empty">No dishes in the menu match your saved diet and allergen settings right now.</p>}
        <Alert>{recommendationError}</Alert><Alert tone="success">{cartMessage}</Alert>
      </section>}

      {busy && <div className="chat-message assistant chat-thinking">
        <div className="message-bubble"><Spinner label={activity || 'Genie is thinking'} /></div>
      </div>}

      {busy && trace.length > 0 && <div className="chat-live-tool-trace" aria-live="polite">
        <strong><Bot size={15} /> Live MCP activity</strong>
        {trace.slice(-4).map((item, index) =>
          <div key={`${item.name || item.tool || 'tool'}-${index}`}>
            <span>{item.name || item.tool || 'MCP tool'}</span>
            <small>{toolActivityText(item)}</small>
          </div>)}
      </div>}
      <div ref={endRef} />
    </section>

    <Alert>{error}</Alert>
    {trace.length > 0 && !busy && <details className="tool-activity">
      <summary>Recent tool activity <span>{trace.length}</span></summary>
      <div>{trace.map((item, index) => <div key={index}>
        <strong>{item.tool || item.name || 'Tool'}</strong>
        <span>{item.execution_result || item.result || (item.success === false ? 'Failed' : 'Completed')}</span>
        {item.error_category && <small>{item.error_category}</small>}
      </div>)}</div>
    </details>}

    <div className="chat-compose-area">
      {voiceStatus && <p className="chat-voice-status" role="status" aria-live="polite">{voiceStatus}</p>}
      <div className="chat-composer-wrap" ref={voiceMenuRef}>
        <form className="chat-composer" onSubmit={(event) => { event.preventDefault(); send(); }}>
          <input value={input} onChange={(event) => setInput(event.target.value)} placeholder="Tell Genie what sounds good…" aria-label="Message Genie" disabled={busy} />
          <button className={`button button-secondary chat-voice-mic${listening ? ' recording' : ''}`} type="button" onClick={toggleListening} disabled={busy} aria-label={listening ? 'Stop voice input' : 'Start voice input'} aria-pressed={listening}>
            {listening ? <MicOff size={18} /> : <Mic size={18} />}
            <span>{listening ? 'Listening' : 'Speak'}</span>
          </button>
          <button className="button button-primary chat-send-button" disabled={!input.trim() || busy} aria-label="Send message">
            <Send size={17} /><span>Send</span>
          </button>
          <button
            ref={voiceMenuButtonRef}
            className="button button-secondary chat-options-trigger"
            type="button"
            onClick={() => setVoiceMenuOpen((open) => !open)}
            aria-label="Voice settings"
            aria-expanded={voiceMenuOpen}
            aria-controls={voiceMenuOpen ? 'chat-voice-settings-menu' : undefined}
            title="Voice settings"
          >
            <MoreVertical size={18} />
          </button>
        </form>
        {voiceMenuOpen && <div className="chat-voice-menu" id="chat-voice-settings-menu" aria-label="Voice settings">
          <label htmlFor="chat-voice-language">Voice input language</label>
          <select id="chat-voice-language" value={voiceLanguage} onChange={(event) => updateVoiceLanguage(event.target.value)} disabled={listening}>
            <option value="en-IN">English (India)</option>
            <option value="hi-IN">Hindi (India)</option>
          </select>
          <button className="chat-voice-menu-action" type="button" onClick={() => { toggleVoiceOutput(); setVoiceMenuOpen(false); }} aria-pressed={voiceEnabled}>
            {voiceEnabled ? <Volume2 size={16} /> : <VolumeX size={16} />}
            <span>Voice replies</span>
            <strong>{voiceEnabled ? 'On' : 'Off'}</strong>
          </button>
          {speaking && <button className="chat-voice-menu-action stop-speaking-action" type="button" onClick={() => { stopSpeaking(); setVoiceMenuOpen(false); }}>
            <Square size={15} /><span>Stop speaking</span>
          </button>}
        </div>}
      </div>
      <div className="chat-footnote">Dietary and allergen preferences apply. Review before confirming.</div>
    </div>
  </div>;
}

function recognitionErrorMessage(code) {
  if (code === 'not-allowed' || code === 'service-not-allowed') return 'Microphone permission was denied. Allow microphone access to use voice input.';
  if (code === 'no-speech') return 'No speech was detected. Try again or type your message.';
  if (code === 'audio-capture') return 'No microphone was found. Connect a microphone or type your message.';
  if (code === 'language-not-supported') return 'This browser does not support the selected voice language. Choose another language or type your message.';
  return 'Voice input could not be completed. Try again or type your message.';
}

function describeActivity(event) {
  if (event.node === 'model') return 'Genie is thinking…';
  if (event.node === 'mcp_tools') {
    const latestTool = event.tool_trace?.[event.tool_trace.length - 1];
    return latestTool ? `Genie checked ${latestTool.name || latestTool.tool || 'a tool'}…` : 'Genie is checking restaurant information…';
  }
  return 'Genie is working on your request…';
}

function toolActivityText(item) {
  if (item.reused) return 'Reused results from this conversation';
  if (item.blocked) return `Not run: ${String(item.blocked).replace(/_/g, ' ')}`;
  if (item.success === false) return 'Could not complete';
  return item.executed === false ? 'Skipped' : 'Complete';
}
