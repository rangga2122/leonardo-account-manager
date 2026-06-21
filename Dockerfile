FROM node:18-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=build /app/dist ./dist
COPY server.py .
RUN mkdir -p data
EXPOSE 1941
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "1941"]
