/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Clinical precision color palette
        clinical: {
          50: '#e6f0ff',
          100: '#b3d1ff',
          200: '#80b3ff',
          300: '#4d94ff',
          400: '#1a75ff',
          500: '#0056e0',  // Primary cyan-blue
          600: '#0043ad',
          700: '#00307a',
          800: '#001d47',
          900: '#000a14',
          // Semantic tokens (matching CSS variables in globals.css)
          darkest: '#0d1321',
          navy: '#16213e',
          blue: '#0f3460',
          accent: '#533483',
          text: '#e6f0ff',
          'text-dim': '#94a3b8',
          border: '#334e68',
        },
        navy: {
          50: '#f0f4f8',
          100: '#d9e2ec',
          200: '#bcccdc',
          300: '#9fb3c8',
          400: '#829ab1',
          500: '#627d98',
          600: '#486581',
          700: '#334e68',
          800: '#243b53',
          900: '#16213e',  // Deep navy base
          950: '#0d1321',  // Darkest navy
        },
        // Segmentation colors
        segment: {
          et: '#ff3b3b',      // ET - Enhancing Tumor (Red)
          snfh: '#ffd93b',    // SNFH - Surrounding FLAIR (Yellow)
          netc: '#6bcf7f',    // NETC - Non-Enhancing (Green)
          rc: '#4d9de0',      // RC - Resection Cavity (Blue)
        },
      },
      fontFamily: {
        sans: ['Outfit', 'system-ui', 'sans-serif'],
        mono: ['Geist Mono', 'Monaco', 'Courier New', 'monospace'],
      },
      animation: {
        'fade-in': 'fadeIn 0.3s ease-in-out',
        'slide-in': 'slideIn 0.4s cubic-bezier(0.16, 1, 0.3, 1)',
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideIn: {
          '0%': { transform: 'translateY(10px)', opacity: '0' },
          '100%': { transform: 'translateY(0)', opacity: '1' },
        },
      },
    },
  },
  plugins: [],
}
