FROM node:22-alpine
WORKDIR /workspace/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
ENV API_PROXY_TARGET=http://api:8000
EXPOSE 5173
CMD ["npm", "run", "dev"]
