FROM node:20-alpine AS builder
ARG NPM_REGISTRY=https://registry.npmjs.org
WORKDIR /app
COPY package.json package-lock.json ./
RUN if [ "$NPM_REGISTRY" != "https://registry.npmjs.org" ]; then \
        npm config set registry "$NPM_REGISTRY"; \
    fi && \
    npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
