"""Move operational settings from container env to DB, preserving effective values.
Run inside the bot; no credentials or values are printed. --apply performs migration.
"""
import asyncio, json, os, sys
from pathlib import Path
from sqlalchemy import select
from app.config import settings
from app.database.database import AsyncSessionLocal
from app.database.models import SystemSetting
from app.database.crud.system_setting import upsert_system_setting
from app.services.system_settings_service import BotConfigurationService as S

MANAGED_KEYS = set('''AVAILABLE_LANGUAGES CABINET_ENABLED CHANNEL_DISABLE_TRIAL_ON_UNSUBSCRIBE
CHANNEL_IS_REQUIRED_SUB CHANNEL_REQUIRED_FOR_ALL CONNECT_BUTTON_MODE DEFAULT_DEVICE_LIMIT
DEFAULT_LANGUAGE ENABLE_LOGO_MODE HAPP_CRYPTOLINK_REDIRECT_TEMPLATE HAPP_DOWNLOAD_LINK_ANDROID
HAPP_DOWNLOAD_LINK_IOS HAPP_DOWNLOAD_LINK_MACOS HAPP_DOWNLOAD_LINK_WINDOWS LANGUAGE_SELECTION_ENABLED
LOGO_FILE MENU_BUTTON_WEBAPP_ENABLED MINIAPP_SUPPORT_TYPE MINIAPP_SUPPORT_URL MINIAPP_TICKETS_ENABLED
PLATEGA_ACTIVE_METHODS PLATEGA_ENABLED PLATEGA_INLINE_METHODS PLATEGA_RECURRENT_ENABLED
PLATEGA_REVIEW_CODEWORD_ENABLED ROBOKASSA_ENABLED SALES_MODE SUPPORT_MENU_ENABLED SUPPORT_SYSTEM_MODE
SUPPORT_TOPUP_ENABLED SUPPORT_USERNAME TELEGRAM_STARS_ENABLED TIMEZONE TRIAL_DEVICE_LIMIT
TRIAL_DURATION_DAYS TRIAL_PAYMENT_ENABLED TRIAL_TRAFFIC_LIMIT_GB WEB_API_ENABLED'''.split())

async def main():
 await S.initialize(sync_web_api_token=False)
 keys=sorted(MANAGED_KEYS & S._env_override_keys & S._definitions.keys())
 assert not any(S.is_secret_key(k) for k in keys)
 values={k:getattr(settings,k) for k in keys}
 async with AsyncSessionLocal() as db:
  rows=(await db.execute(select(SystemSetting).where(SystemSetting.key.in_(keys)))).scalars().all()
  if '--apply' in sys.argv:
   target=Path('/tmp/admin-migration.json')
   target.write_text(json.dumps({'keys':keys,'effective':values,'previous_db':{r.key:r.value for r in rows}},ensure_ascii=False));target.chmod(0o600)
   for k in keys:await upsert_system_setting(db,k,S.serialize_value(k,values[k]))
   await db.commit()
 print('Migrated' if '--apply' in sys.argv else 'Migration candidates',len(keys),','.join(keys))
asyncio.run(main())
