FROM node:22-alpine

WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund

COPY tsconfig.json next.config.ts tailwind.config.ts postcss.config.mjs ./
COPY app ./app
COPY logic ./logic
COPY integration ./integration
COPY orchestration ./orchestration
COPY security ./security

RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]

