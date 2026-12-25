/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        genie: {
          purple: '#6D28D9', violet: '#8B5CF6', lavender: '#C4B5FD',
          canvas: '#F5F3FF', ink: '#211A2E', muted: '#71677F', line: '#E9DFFB',
        },
      },
      boxShadow: {
        soft: '0 14px 42px rgba(63, 31, 112, 0.08)',
        float: '0 22px 70px rgba(66, 36, 112, 0.14)',
      },
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
    },
  },
  plugins: [],
};
