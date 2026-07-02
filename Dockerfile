FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy API code
COPY app/ /app/app/

# Copy built frontend
COPY frontend/dist/ /app/static/

# Copy CSV data for seeding
COPY Item_Code_Property.csv /app/Item_Code_Property.csv

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
