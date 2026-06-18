# ── Stage 1: deps ────────────────────────────────────────────────────
FROM node:22-alpine AS deps
WORKDIR /app
RUN npm install -g pnpm@10
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# ── Stage 2: builder ─────────────────────────────────────────────────
FROM node:22-alpine AS builder
WORKDIR /app
RUN npm install -g pnpm@10
COPY --from=deps /app/node_modules ./node_modules
COPY . .

ENV NEXT_TELEMETRY_DISABLED=1
ARG NEXT_PUBLIC_ML_URL=http://ml-engine:8000
ARG NEXT_PUBLIC_REC_URL=http://recommendation-engine:8001
ARG NEXT_PUBLIC_NOT_URL=http://notifications:8002
ENV NEXT_PUBLIC_ML_URL=$NEXT_PUBLIC_ML_URL
ENV NEXT_PUBLIC_REC_URL=$NEXT_PUBLIC_REC_URL
ENV NEXT_PUBLIC_NOT_URL=$NEXT_PUBLIC_NOT_URL

RUN pnpm build

# ── Stage 3: runner ──────────────────────────────────────────────────
FROM node:22-alpine AS runner
WORKDIR /app

ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

RUN addgroup --system --gid 1001 nodejs && \
    adduser  --system --uid 1001 nextjs

COPY --from=builder /app/public ./public
COPY --from=builder --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /app/.next/static ./.next/static

USER nextjs
EXPOSE 3000

CMD ["node", "server.js"]
