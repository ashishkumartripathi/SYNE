/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: {
          DEFAULT: '#FAF7F2',
          deep: '#F0EAE0',
          card: '#FFFEFA',
        },
        canvas: '#FAF7F2',
        surface: '#FFFEFA',
        charcoal: {
          DEFAULT: '#0E0D0C',
          soft: '#171513',
          elevated: '#211E1B',
          ink: '#F8F4ED',
          muted: '#A39C93',
        },
        ink: {
          DEFAULT: '#121110',
          soft: '#302D2A',
          muted: '#6E6860',
          faint: '#A19B92',
        },
        line: {
          DEFAULT: '#E6DFD5',
          strong: '#CEC5B9',
        },
        brand: {
          50: '#FDF3EC',
          100: '#FADFD0',
          200: '#F4BC9E',
          300: '#EB8F62',
          400: '#E5632F',
          500: '#CC3F16',
          600: '#AA2E11',
          700: '#8A220D',
          800: '#59160A',
          900: '#240B06',
        },
        signal: {
          DEFAULT: '#FF5A1F',
          soft: '#FFF1EA',
          deep: '#C93610',
          crimson: '#961A12',
        },
        success: {
          DEFAULT: '#157A54',
          soft: '#E8F6EE',
        },
        warn: { DEFAULT: '#B85D0E', soft: '#FEF2E4' },
        danger: { DEFAULT: '#C83232', soft: '#FDECEC' },
      },
      fontFamily: {
        display: ['"Instrument Serif"', '"Iowan Old Style"', 'Palatino', 'Georgia', 'serif'],
        sans: ['Inter', '"Segoe UI Variable Text"', '"Segoe UI"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', '"Cascadia Mono"', 'Consolas', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        'display-xl': ['clamp(3rem, 5.8vw, 5.15rem)', { lineHeight: '0.98', letterSpacing: '-0.028em' }],
        'display-lg': ['clamp(2.25rem, 4.2vw, 3.65rem)', { lineHeight: '1.03', letterSpacing: '-0.022em' }],
        'display-md': ['clamp(1.85rem, 3vw, 2.75rem)', { lineHeight: '1.08', letterSpacing: '-0.016em' }],
        eyebrow: ['0.6875rem', { lineHeight: '1', letterSpacing: '0.18em' }],
      },
      boxShadow: {
        card: '0 1px 2px rgba(18,17,16,0.04), 0 10px 28px -14px rgba(18,17,16,0.10)',
        lift: '0 4px 12px rgba(18,17,16,0.08), 0 24px 48px -18px rgba(169,46,17,0.18)',
        ember: '0 24px 60px -20px rgba(255,90,31,0.28)',
        inset: 'inset 0 1px 0 rgba(255,255,255,0.85)',
      },
      borderRadius: {
        xl2: '1.25rem',
      },
      transitionTimingFunction: {
        out: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      keyframes: {
        rise: {
          '0%': { opacity: '0', transform: 'translateY(14px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        breathe: {
          '0%, 100%': { opacity: '0.4' },
          '50%': { opacity: '0.85' },
        },
        sweep: {
          '0%': { transform: 'translateY(-100%)' },
          '100%': { transform: 'translateY(240%)' },
        },
      },
      animation: {
        rise: 'rise 0.7s cubic-bezier(0.22,1,0.36,1) both',
        breathe: 'breathe 3.2s ease-in-out infinite',
        sweep: 'sweep 2.4s ease-in-out infinite',
      },
    },
  },
  plugins: [],
}
