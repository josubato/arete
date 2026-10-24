// Naglowki bezpieczenstwa wspolne dla wszystkich stron. Content-Security-Policy
// z jednorazowym nonce ustawia middleware.ts (inna dla kazdego zadania).
const securityHeaders = [
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()" },
];

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
  // Lokalnie (docker compose, npm run dev) Next przekazuje /api/* do API, zeby
  // strona i API byly pod jednym adresem - ciasteczko sesji dziala bez CORS.
  // W chmurze /api/* kieruje load balancer, a obraz budujemy bez tej zmiennej.
  async rewrites() {
    const api = process.env.API_INTERNAL_URL;
    return api ? [{ source: "/api/:path*", destination: `${api}/api/:path*` }] : [];
  },
};

export default nextConfig;
