FROM mcr.microsoft.com/playwright:v1.66.1-noble

WORKDIR /app
COPY package.json canary.mjs ./
RUN npm install --omit=dev

USER pwuser
EXPOSE 9108
CMD ["node", "canary.mjs"]
