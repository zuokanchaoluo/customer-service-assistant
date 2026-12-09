FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /opt/customer-service
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir \
    --index-url https://download.pytorch.org/whl/cpu "torch>=2.6,<3"

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY setup.py ./
COPY support_assistant ./support_assistant
RUN python -m pip install --no-cache-dir --no-deps . \
    && python -I -c "from importlib.resources import files; assert files('support_assistant.api').joinpath('templates/inspect.html').is_file(); assert files('support_assistant.dialogue_understanding.generator').joinpath('templates/command_prompt.jinja2').is_file()"

COPY demo ./demo
WORKDIR /opt/customer-service/demo

CMD ["python", "-m", "support_assistant", "inspect", "--model", ".", "--host", "0.0.0.0", "--port", "5005", "--no-browser"]
