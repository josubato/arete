FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
# dokladnie wersje z lockfile (powtarzalny build, zgodny z npm audit)
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS builder
WORKDIR /app
# lokalnie http://api:8000 (Next przekazuje /api/* dalej); w chmurze puste - /api/* kieruje load balancer
ARG API_INTERNAL_URL=""
ENV API_INTERNAL_URL=$API_INTERNAL_URL
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
COPY --from=builder --chown=node:node /app/public ./public
# uzytkownik `node` z obrazu bazowego - bez roota
USER node
EXPOSE 3000
CMD ["node", "server.js"]
