const API_BASE = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message, status, retryAfter = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

async function request(path, { token, method = 'GET', body, signal } = {}) {
  const headers = { Accept: 'application/json' };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new ApiError('Could not reach Twiggy Genie. Check that the backend is running and try again.', 0);
  }
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const validationError = Array.isArray(payload.detail) ? payload.detail[0] : null;
    const validationMessage = typeof validationError?.msg === 'string'
      ? validationError.msg.replace(/^Value error,\s*/, '')
      : null;
    const detail = typeof payload.detail === 'string'
      ? payload.detail
      : validationMessage || 'The request could not be completed.';
    throw new ApiError(detail, response.status, response.headers.get('Retry-After'));
  }
  return payload;
}

async function consumeSse(response, onEvent, streamName) {
  const chatMessages = streamName === 'chat';
  if (!response.body) throw new ApiError(`The ${streamName} stream was empty.`, 502);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let completion = null;

  function dispatch(eventText) {
    const data = eventText.split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).replace(/^ /, ''))
      .join('\n');
    if (!data) return;

    let event;
    try {
      event = JSON.parse(data);
    } catch {
      throw new ApiError(
        chatMessages ? 'Genie returned an invalid streaming event.' : 'Genie returned an invalid order tracking event.',
        502,
      );
    }
    onEvent?.(event);
    if (event.type === 'error') {
      throw new ApiError(
        event.message || (chatMessages ? 'Genie could not complete your request.' : 'Genie could not complete order tracking.'),
        Number(event.status) || 502,
        event.retry_after == null ? null : String(event.retry_after),
      );
    }
    if (event.type === 'complete') completion = event;
  }

  try {
    while (true) {
      let chunk;
      try {
        chunk = await reader.read();
      } catch (error) {
        if (error.name === 'AbortError') throw error;
        throw new ApiError(
          chatMessages ? 'The chat stream was interrupted. Please try again.' : 'The order tracking stream was interrupted. Please try again.',
          0,
        );
      }
      if (chunk.done) {
        buffer += decoder.decode();
        if (buffer.trim()) dispatch(buffer);
        break;
      }

      buffer += decoder.decode(chunk.value, { stream: true });
      const events = buffer.split(/\r?\n\r?\n/);
      buffer = events.pop() || '';
      events.forEach(dispatch);
    }
  } finally {
    reader.releaseLock();
  }

  if (!completion) {
    throw new ApiError(
      chatMessages
        ? 'The chat stream ended before Genie completed its response.'
        : 'The order tracking stream ended before it completed.',
      502,
    );
  }
  return completion;
}

export const api = {
  createSession: (profile) => request('/api/eval/token', { method: 'POST', body: profile }),
  me: (token) => request('/api/me', { token }),
  register: (details) => request('/api/auth/register', { method: 'POST', body: details }),
  login: (credentials) => request('/api/auth/login', { method: 'POST', body: credentials }),
  account: (token) => request('/api/auth/me', { token }),
  saveProfile: (token, profile) => request('/api/profile', { token, method: 'PUT', body: profile }),
  savePreferences: (token, preferences) => request('/api/profile/preferences', {
    token, method: 'PUT', body: preferences,
  }),
  logout: (token) => request('/api/auth/logout', { token, method: 'POST', body: {} }),
  restaurants: (filters, signal) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => {
      if (value !== '' && value !== null && value !== undefined) params.set(key, String(value));
    });
    return request(`/api/restaurants${params.size ? `?${params}` : ''}`, { signal });
  },
  menu: (restaurantId, signal) => request(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`, { signal }),
  timeRecommendations: (token, signal) => request('/api/recommendations/time', { token, signal }),
  cart: (token) => request('/api/cart', { token }),
  addCartItem: (token, dishId, quantity = 1) => request('/api/cart/items', {
    token, method: 'POST', body: { dish_id: dishId, quantity },
  }),
  updateCartItem: (token, dishId, quantity) => request(`/api/cart/items/${encodeURIComponent(dishId)}`, {
    token, method: 'PATCH', body: { quantity },
  }),
  removeCartItem: (token, dishId) => request(`/api/cart/items/${encodeURIComponent(dishId)}`, {
    token, method: 'DELETE',
  }),
  previewOrder: (token) => request('/api/orders/preview', { token, method: 'POST', body: {} }),
  placeOrder: (token, confirmationId, confirmHighValue) => request('/api/orders', {
    token, method: 'POST', body: { confirmation_id: confirmationId, confirm_high_value: confirmHighValue },
  }),
  orders: (token) => request('/api/orders', { token }),
  trackOrder: (token, orderId) => request(`/api/orders/${encodeURIComponent(orderId)}/track`, { token }),
  trackOrderStream: async (token, orderId, onEvent, signal) => {
    let response;
    try {
      response = await fetch(`${API_BASE}/api/orders/${encodeURIComponent(orderId)}/track/stream`, {
        headers: {
          Authorization: `Bearer ${token}`,
          Accept: 'text/event-stream',
        },
        signal,
      });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new ApiError('Could not reach live order tracking. Check that the backend is running and try again.', 0);
    }
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const detail = typeof payload.detail === 'string' ? payload.detail : 'Live order tracking failed.';
      throw new ApiError(detail, response.status, response.headers.get('Retry-After'));
    }
    return consumeSse(response, onEvent, 'order tracking');
  },
  cancelOrder: (token, orderId) => request(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { token, method: 'POST', body: {} }),
  createGroupOrder: (token) => request('/api/groups', { token, method: 'POST', body: {} }),
  groupOrders: (token) => request('/api/groups', { token }),
  joinGroupOrder: (token, invitationToken) => request('/api/groups/join', {
    token, method: 'POST', body: { invitation_token: invitationToken },
  }),
  groupOrder: (token, groupId) => request(`/api/groups/${encodeURIComponent(groupId)}`, { token }),
  addGroupItem: (token, groupId, dishId, quantity = 1) => request(`/api/groups/${encodeURIComponent(groupId)}/items`, {
    token, method: 'POST', body: { dish_id: dishId, quantity },
  }),
  updateGroupItem: (token, groupId, itemId, quantity) => request(`/api/groups/${encodeURIComponent(groupId)}/items/${encodeURIComponent(itemId)}`, {
    token, method: 'PATCH', body: { quantity },
  }),
  removeGroupItem: (token, groupId, itemId) => request(`/api/groups/${encodeURIComponent(groupId)}/items/${encodeURIComponent(itemId)}`, {
    token, method: 'DELETE',
  }),
  submitGroupOrder: (token, groupId, confirmHighValue = false) => request(`/api/groups/${encodeURIComponent(groupId)}/submit`, {
    token, method: 'POST', body: { confirm_high_value: confirmHighValue },
  }),
  cancelGroupOrder: (token, groupId) => request(`/api/groups/${encodeURIComponent(groupId)}/cancel`, {
    token, method: 'POST', body: {},
  }),
  chat: (token, message, threadId) => request('/api/agent/chat', {
    token, method: 'POST', body: { message, thread_id: threadId },
  }),
  chatStream: async (token, message, threadId, onEvent) => {
    let response;
    try {
      response = await fetch(`${API_BASE}/api/agent/chat/stream`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify({ message, thread_id: threadId }),
      });
    } catch (error) {
      if (error.name === 'AbortError') throw error;
      throw new ApiError('Could not reach Twiggy Genie. Check that the backend is running and try again.', 0);
    }

    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const detail = typeof payload.detail === 'string'
        ? payload.detail
        : payload.detail?.[0]?.msg || 'Streaming request failed.';
      throw new ApiError(detail, response.status, response.headers.get('Retry-After'));
    }
    return consumeSse(response, onEvent, 'chat');
  },
};

export function explainError(error) {
  if (!(error instanceof ApiError)) return error?.message || 'Something went wrong. Please try again.';
  if (error.status === 401) return 'Your session has expired. Start a new session to continue.';
  if (error.status === 409 && /dietary|allergen|profile/i.test(error.message)) {
    return 'This item is not available for your diet or allergy settings.';
  }
  if (error.status === 429) {
    return `Genie is taking a short pause${error.retryAfter ? ` (try again after ${error.retryAfter} seconds)` : ''}. Your message was not completed.`;
  }
  if (error.status === 503) return 'Genie is temporarily unavailable. Please try again shortly.';
  return error.message;
}
