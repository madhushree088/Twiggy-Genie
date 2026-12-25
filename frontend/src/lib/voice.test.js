import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createSpeechRecognition,
  getSpeechSynthesis,
  selectSpeechVoice,
  speechLanguage,
} from './voice.js';

test('speech recognition uses the selected language and exposes an editable transcript callback', () => {
  class FakeRecognition {}
  const received = [];
  const recognition = createSpeechRecognition('hi-IN', {
    onTranscript: (text) => received.push(text),
  }, { SpeechRecognition: FakeRecognition });

  assert.equal(recognition.lang, 'hi-IN');
  assert.equal(recognition.interimResults, true);
  assert.equal(recognition.continuous, false);
  recognition.onresult({ results: [[{ transcript: 'Mujhe biryani ' }], [{ transcript: 'chahiye' }]] });
  assert.deepEqual(received, ['Mujhe biryani chahiye']);
});

test('speech recognition and synthesis are detected gracefully when unavailable', () => {
  assert.equal(createSpeechRecognition('en-IN', {}, {}), null);
  assert.equal(getSpeechSynthesis({}), null);
});

test('speech language follows Hindi script and common Hinglish markers', () => {
  assert.equal(speechLanguage('मुझे डोसा चाहिए'), 'hi-IN');
  assert.equal(speechLanguage('Mujhe ek dosa chahiye'), 'hi-IN');
  assert.equal(speechLanguage('I would like a dosa'), 'en-IN');
});

test('speech voice selection prefers the response language and falls back safely', () => {
  const voices = [
    { name: 'English India', lang: 'en-IN' },
    { name: 'Hindi India', lang: 'hi-IN' },
  ];
  assert.equal(selectSpeechVoice('Mujhe dosa chahiye', voices), voices[1]);
  assert.equal(selectSpeechVoice('Please find dosa', voices), voices[0]);
  assert.equal(selectSpeechVoice('नमस्ते', [voices[0]]), voices[0]);
  assert.equal(selectSpeechVoice('Hello', []), null);
});
