cd backend
if (-not (Test-Path .venv)) {
    python -m venv .venv
}
.\.venv\Scripts\activate
pip install -r requirements.txt
if (-not (Test-Path .env)) {
    Copy-Item ..\.env.example .env
    Write-Host "已生成 backend/.env，请先根据需要填写服务密钥后重新运行。"
    exit
}
python run.py
