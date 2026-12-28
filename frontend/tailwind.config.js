/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: '#070D19',
        panel: '#0E172A',
        surface: '#15223D',
        borderline: '#223557',
        accent: '#22D3EE',
        indigoBrand: '#6366F1',
        saffron: '#F59E0B',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        display: ['"Plus Jakarta Sans"', 'Inter', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'Fira Code', 'Consolas', 'monospace'],
      },
      boxShadow: {
        card: '0 8px 28px -12px rgba(2, 6, 23, 0.72), inset 0 1px 0 0 rgba(148, 163, 184, 0.08)',
        glow: '0 0 0 1px rgba(34, 211, 238, 0.22), 0 10px 30px -10px rgba(34, 211, 238, 0.22)',
      },
    },
  },
  plugins: [],
};
