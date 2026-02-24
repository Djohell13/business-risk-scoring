FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# On copie tout le contenu du dossier actuel (.) dans /app
COPY . .

RUN pip3 install --no-cache-dir -r requirements.txt

# Port spécifique à Hugging Face
EXPOSE 7860

ENTRYPOINT ["streamlit", "run", "Expertise_et_vision.py", "--server.port=7860", "--server.address=0.0.0.0"]