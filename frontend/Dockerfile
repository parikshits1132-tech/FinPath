FROM node:22-alpine

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci && sha256sum package-lock.json | awk '{print $1}' > node_modules/.finpath-lock-hash

COPY docker-entrypoint.sh /usr/local/bin/finpath-frontend-entrypoint
RUN chmod +x /usr/local/bin/finpath-frontend-entrypoint

COPY . .

EXPOSE 5173

ENTRYPOINT ["finpath-frontend-entrypoint"]
CMD ["npm", "run", "dev"]
