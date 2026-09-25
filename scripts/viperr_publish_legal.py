"""Publish the reviewed VIPERR legal texts to the bot's existing Info buttons."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from app.database.database import AsyncSessionLocal
from app.services.privacy_policy_service import PrivacyPolicyService
from app.services.public_offer_service import PublicOfferService


ROOT = Path(__file__).resolve().parents[1]
PRIVACY = ROOT / 'docs/viperr/privacy-policy-2026-09-25.html'
AGREEMENT = ROOT / 'docs/viperr/user-agreement-2026-09-25.html'


async def publish() -> None:
    privacy = PRIVACY.read_text(encoding='utf-8').strip()
    agreement = AGREEMENT.read_text(encoding='utf-8').strip()
    if '25 сентября 2026 года' not in privacy or '25 сентября 2026 года' not in agreement:
        raise ValueError('Legal document date missing')

    async with AsyncSessionLocal() as db:
        await PrivacyPolicyService.save_policy(db, 'ru', privacy)
        await PublicOfferService.save_offer(db, 'ru', agreement)
        print('VIPERR legal documents published: privacy policy and user agreement')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--apply', action='store_true', help='Write the documents to the bot database')
    args = parser.parse_args()
    if args.apply:
        asyncio.run(publish())
    else:
        print('Dry run: pass --apply to publish')
