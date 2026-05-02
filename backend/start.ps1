Write-Host "Starting TrustEngine API on http://127.0.0.1:8001"
python -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload
