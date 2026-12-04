# syntax=docker/dockerfile:1
# Kinetune frontend: build the SPA with Node, serve the static files with an
# unprivileged nginx (no Node, no build tools in the runtime image).
# Base images pinned to exact versions (no floating tags).
FROM node:22.12-alpine AS build
WORKDIR /app
# dependencies first: this layer is cached until package*.json change;
# the npm download cache lives in a BuildKit cache mount (reused by the
# next build, never in an image layer)
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci --no-audit --no-fund
# only the files the build needs (no "COPY . .")
COPY index.html vite.config.ts tsconfig.json ./
COPY src ./src
RUN npm run build

# Test image (docker-compose.test.yml): the same dependencies and sources,
# runs the Vitest suite with coverage (thresholds 70 % in vite.config.ts).
# Never shipped: Compose builds the "runtime" target for the application.
FROM build AS test
# Vite writes its bundled config to node_modules/.vite-temp and Vitest its
# cache to node_modules/.vite: only these two directories become writable
# for the non-root user "node" (no recursive chown of node_modules)
RUN mkdir -p node_modules/.vite node_modules/.vite-temp \
 && chown node:node node_modules/.vite node_modules/.vite-temp
USER node
CMD ["npx", "vitest", "run", "--coverage", "--coverage.reportsDirectory=/tmp/coverage"]

FROM nginxinc/nginx-unprivileged:1.30.6-alpine AS runtime
# security fixes of the Alpine packages published after the base image was
# built (found by the image scan); needs root for a moment, --no-cache keeps
# no package index in the layer
USER root
RUN apk upgrade --no-cache
# backend address used by the /api proxy (envsubst at container start)
ENV BACKEND_URL=http://backend:8000 \
    NGINX_ENTRYPOINT_QUIET_LOGS=1
# (quiet: the start-up scripts of the base image print plain-text lines;
#  the access log below is JSON)
COPY nginx/nginx.conf /etc/nginx/nginx.conf
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
# the base image already runs as the non-root user "nginx" (uid 101)
USER 101
EXPOSE 8080
# checked every second while starting (start-period), then every 10 s
HEALTHCHECK --interval=10s --timeout=3s --retries=5 --start-period=30s --start-interval=1s \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"]
# The base image sets STOPSIGNAL SIGQUIT: nginx finishes open requests
# before it exits (graceful shutdown).

# labels last: a new version changes only this metadata, no cached layer above
ARG APP_VERSION=0.1.0
LABEL org.opencontainers.image.title="kinetune-frontend" \
      org.opencontainers.image.description="Kinetune SPA served by nginx" \
      org.opencontainers.image.version="${APP_VERSION}" \
      kinetune.project="kinetune"
