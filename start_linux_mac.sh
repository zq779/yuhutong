#!/usr/bin/env bash
set -e
cd backend
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -r requirements.txt
if [ ! -f .env ]; then
  cp ../.env.example .env
  echo "已生成 backend/.env，请先根据需要填写服务密钥后重新运行。"
  exit 0
fi
python3 run.py
