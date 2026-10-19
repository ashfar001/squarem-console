# Stage 1: build the SQUAREM frontend
FROM node:22 AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Stage 2: Caddy serves the build and proxies the API to the app container
FROM caddy:2
COPY --from=build /web/dist /srv
# deploy/Caddyfile is mounted over this path by docker-compose.yml
EXPOSE 80 443
