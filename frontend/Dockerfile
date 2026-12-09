FROM node:20-alpine AS builder
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
COPY default.conf.template /etc/nginx/templates/default.conf.template
ENV SENTINEL_API_UPSTREAM=http://host.docker.internal:8000
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
