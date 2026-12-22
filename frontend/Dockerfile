# --- deps: installs the locked dependencies ---
FROM node:24-slim AS deps
WORKDIR /app
RUN chown node:node /app
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci

# --- dev: hot reload, used by docker compose (src/ is mounted from the host) ---
FROM deps AS dev
ENV NEXT_TELEMETRY_DISABLED=1
COPY --chown=node:node . .
EXPOSE 3000
CMD ["npm", "run", "dev"]

# --- builder: production build ---
FROM deps AS builder
ENV NEXT_TELEMETRY_DISABLED=1
COPY --chown=node:node . .
# Inlined into the browser bundle: it must be known at build time and can never be a secret
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

# --- runtime: only the traced files, without the full node_modules ---
FROM node:24-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
