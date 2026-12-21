/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        base: '#f7f8fa',
        surface: '#ffffff',
        ink: '#1f2937',
        muted: '#6b7280',
        line: '#e5e7eb',
        good: '#15803d',
        bad: '#b91c1c',
        warn: '#b45309'
      }
    },
  },
  plugins: [],
}
