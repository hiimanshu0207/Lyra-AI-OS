/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      opacity: {
        '2':  '0.02',
        '4':  '0.04',
        '8':  '0.08',
      },
      colors: {
        // Lyra brand palette — deep indigo + vibrant purple
        lyra: {
          50:  '#f5f3ff',
          100: '#ede9fe',
          200: '#ddd6fe',
          300: '#c4b5fd',
          400: '#a78bfa',
          500: '#8b5cf6',
          600: '#7c3aed',
          700: '#6d28d9',
          800: '#5b21b6',
          900: '#4c1d95',
          950: '#2e1065',
        },
        // Surface tokens
        surface: {
          50:  '#0a0a0f',
          100: '#0f0f1a',
          200: '#141424',
          300: '#1a1a2e',
          400: '#20203a',
          500: '#252545',
        },
        // Semantic
        accent: '#8b5cf6',
        'accent-glow': '#a78bfa',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      animation: {
        'pulse-soft': 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'fade-in': 'fadeIn 0.2s ease-out',
        'slide-in': 'slideIn 0.2s ease-out',
        'shimmer': 'shimmer 1.5s infinite',
        'typing': 'typing 1.4s steps(3, end) infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0', transform: 'translateY(4px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        slideIn: {
          '0%': { opacity: '0', transform: 'translateX(-8px)' },
          '100%': { opacity: '1', transform: 'translateX(0)' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        typing: {
          '0%, 60%, 100%': { opacity: '0.2' },
          '30%': { opacity: '1' },
        },
      },
      boxShadow: {
        'glow-sm':  '0 0 10px rgba(139, 92, 246, 0.3)',
        'glow-md':  '0 0 20px rgba(139, 92, 246, 0.4)',
        'glow-lg':  '0 0 40px rgba(139, 92, 246, 0.5)',
        'inner-glow': 'inset 0 0 20px rgba(139, 92, 246, 0.1)',
      },
      backdropBlur: {
        xs: '2px',
      },
    },
  },
  plugins: [],
}
