FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY index.html style.css tsconfig.json ./
COPY src ./src
RUN npm run build

FROM node:22-alpine
WORKDIR /app
COPY server.mjs trace.mjs ./
COPY --from=build /app/dist ./dist
USER node
EXPOSE 8080
CMD ["node","server.mjs"]
