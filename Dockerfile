# Dedicated OFFLINE synthetic-test image, not a deployed prediction service.
FROM python:3.12-slim
WORKDIR /lab
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/lab/src
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements*.txt ./
RUN python -m pip install --no-cache-dir -r requirements-full.txt
COPY pyproject.toml uv.lock README.md LICENSE runner.py ./
COPY src/ src/
COPY tests/ tests/
COPY notebooks/ notebooks/
COPY docs/ docs/
RUN python -c "import pandas, numpy, pyarrow, sklearn, joblib, xgboost, lightgbm, catboost, optuna, pytest, nbformat, IPython, matplotlib"
CMD ["python", "runner.py", "tests", "run", "--all"]
