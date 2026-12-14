FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn
COPY . .
ENV GREENLEAF_DB=/data/greenleaf.db FLASK_DEBUG=0
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "python seed_data.py && gunicorn -b 0.0.0.0:8000 'app:create_app()'"]
