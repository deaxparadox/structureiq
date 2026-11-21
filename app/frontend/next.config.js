/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  // The app doesn't use next/image. Turning the optimizer off takes the /_next/image
  // endpoint (the source of several Next.js 14 advisories) out of the running server.
  images: { unoptimized: true },
}
module.exports = nextConfig
