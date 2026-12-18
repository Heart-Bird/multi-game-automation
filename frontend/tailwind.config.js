export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      boxShadow: {
        card: '0 2px 12px -2px rgba(15, 23, 42, 0.06), 0 1px 3px rgba(15, 23, 42, 0.04)',
        'card-hover': '0 10px 28px -6px rgba(79, 70, 229, 0.14), 0 4px 10px -2px rgba(15, 23, 42, 0.05)',
        float: '0 20px 44px -10px rgba(79, 70, 229, 0.28), 0 8px 18px -6px rgba(15, 23, 42, 0.14)',
      },
    },
  },
  plugins: [],
}
