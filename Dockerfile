FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY telegram_free_games_bot ./telegram_free_games_bot
COPY PHASE-0-VERIFICATION.md .
RUN mkdir -p data logs
CMD ["python", "-m", "telegram_free_games_bot.main"]
