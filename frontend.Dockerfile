# Node.js frontend: serves the web pages and passes /api requests to the backend.
FROM node:24-alpine

ENV NODE_ENV=production \
    HOST=0.0.0.0 \
    PORT=3000 \
    API_HOST=backend \
    API_PORT=8000

WORKDIR /app
COPY package.json server.js ./
COPY public ./public

USER node
EXPOSE 3000
CMD ["node", "server.js"]
