/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: { extend: { colors: { brand: { 50:'#effbff', 100:'#dff7ff', 400:'#16C2FF', 500:'#00aeea', 600:'#008bc0' } }, boxShadow: { soft:'0 8px 30px rgba(15,23,42,.07)' } } },
  plugins: [],
}
