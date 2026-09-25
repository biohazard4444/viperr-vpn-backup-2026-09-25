"""Public payment page and callback for ELPLAT dynamic SBP QR orders."""

from __future__ import annotations

import base64
import html
import io
import json
import re

import qrcode
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select

from app.database.database import AsyncSessionLocal
from app.database.models import ElplatPayment
from app.services.elplat_payment_service import settle_callback
from app.services.elplat_service import ElplatError, valid_qr_data


def create_elplat_router() -> APIRouter:
    router = APIRouter()

    @router.get('/elplat/pay/{order_id}', response_class=HTMLResponse)
    async def payment_page(order_id: str) -> HTMLResponse:
        if not re.fullmatch(r'[0-9a-f]{32}', order_id):
            return HTMLResponse('Платёж не найден', status_code=404)
        async with AsyncSessionLocal() as db:
            payment = (await db.execute(
                select(ElplatPayment).where(ElplatPayment.order_id == order_id)
            )).scalar_one_or_none()
        if not payment or not payment.qr_data or not valid_qr_data(payment.qr_data):
            return HTMLResponse('Платёж не найден', status_code=404)

        image = qrcode.make(payment.qr_data)
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        qr_png = base64.b64encode(buffer.getvalue()).decode('ascii')
        qr_link = html.escape(payment.qr_data, quote=True)
        amount = html.escape(f'{payment.amount_kopeks / 100:.2f}')
        safe_order = html.escape(order_id, quote=True)
        page = f'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>СБП — VIPERR VPN</title><style>
body{{font:16px system-ui,sans-serif;background:#101020;color:white;text-align:center;margin:0;padding:2rem 1rem}}
main{{max-width:480px;margin:auto;background:#22223d;border-radius:20px;padding:2rem}}
.qr{{width:300px;height:300px;max-width:100%;background:#fff;padding:8px;box-sizing:border-box}}
.sbp{{height:35px;background:white;padding:5px;border-radius:6px;vertical-align:middle}}
a.pay{{display:block;background:#1d1346;color:#D0CFD8;padding:1rem;margin:1.5rem 0;border-radius:10px;text-decoration:none}}
.ok{{color:#76e2a1;font-size:1.4rem}}</style></head><body><main>
<h1>VIPERR VPN</h1><p>Оплата по СБП: <strong>{amount} ₽</strong></p>
<img class="qr" alt="QR код для оплаты" src="data:image/png;base64,{qr_png}">
<p><img class="sbp" alt="СБП" src="https://retail.el-plat.ru/img/logo_sbp.png"></p>
<p>Откройте мобильное приложение вашего банка, выберите оплату по QR и подтвердите платёж.</p>
<a class="pay" href="{qr_link}">Оплатить в приложении банка</a>
<p id="result">Ожидаем подтверждение оплаты…</p>
<p>Расчёты осуществляет НКО ЭЛПЛАТ.<br>Контактный номер: *2717 (с мобильного бесплатно).</p>
</main><script>
async function check() {{
  try {{ const r = await fetch('/elplat/pay/{safe_order}/status', {{cache:'no-store'}});
    const j = await r.json(); if (j.paid) {{
      document.getElementById('result').innerHTML = '<span class="ok">✅ Оплата прошла. Баланс пополнен.</span>';
      return;
    }} }} catch (_) {{}}
  setTimeout(check, 4000);
}}
check();
</script></body></html>'''
        return HTMLResponse(page, headers={'Cache-Control': 'no-store'})

    @router.get('/elplat/pay/{order_id}/status')
    async def payment_status(order_id: str) -> JSONResponse:
        if not re.fullmatch(r'[0-9a-f]{32}', order_id):
            return JSONResponse({'error': 'not_found'}, status_code=404)
        async with AsyncSessionLocal() as db:
            payment = (await db.execute(
                select(ElplatPayment.status).where(ElplatPayment.order_id == order_id)
            )).scalar_one_or_none()
        if payment is None:
            return JSONResponse({'error': 'not_found'}, status_code=404)
        return JSONResponse({'paid': payment == 'paid'}, headers={'Cache-Control': 'no-store'})

    @router.post('/elplat/callback/{order_id}')
    async def payment_callback(order_id: str, request: Request) -> JSONResponse:
        if not re.fullmatch(r'[0-9a-f]{32}', order_id):
            return JSONResponse({'status': False}, status_code=404)
        raw = await request.body()
        if not raw or len(raw) > 16384:
            return JSONResponse({'status': False}, status_code=400)
        try:
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError('Invalid callback shape')
            async with AsyncSessionLocal() as db:
                completed = await settle_callback(db, order_id=order_id, payload=payload)
        except (ValueError, ElplatError):
            completed = False
        except Exception:
            # A transient DB/provider failure should be retried by the bank.
            return JSONResponse({'status': False}, status_code=503)
        return JSONResponse({'status': completed}, status_code=200 if completed else 409)

    return router
