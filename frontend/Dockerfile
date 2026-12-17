FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY app.jsx ./
RUN npm run build

FROM node:24-alpine
WORKDIR /app
COPY --from=build /app/dist/ dist/
COPY server.mjs style.css index.html ./
USER node
CMD ["node", "server.mjs", "--container"]
