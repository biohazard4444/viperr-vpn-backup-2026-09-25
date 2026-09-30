import inspect
from html.parser import HTMLParser
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from aiogram import Dispatcher, types
from app.handlers import admin
from app.handlers.admin import tariffs
from app.handlers.admin import bot_configuration as ui, pricing
from app.keyboards import admin as keyboards
from app.services.system_settings_service import bot_configuration_service as svc


class Validator(HTMLParser):
    def __init__(self):
        super().__init__();self.stack=[];self.errors=[]
    def handle_starttag(self,tag,attrs):
        if tag not in {'b','strong','i','em','u','ins','s','strike','del','a','code','pre','blockquote','tg-spoiler','span','tg-emoji'}:
            self.errors.append('unsupported:'+tag)
        self.stack.append(tag)
    def handle_endtag(self,tag):
        if not self.stack or self.stack[-1]!=tag:self.errors.append('unbalanced:'+tag)
        else:self.stack.pop()


@pytest.mark.asyncio
async def test_admin_surfaces_have_valid_html_and_routed_callbacks(monkeypatch):
    monkeypatch.setattr(svc,'_env_override_keys',set())
    svc.initialize_definitions()
    dp=Dispatcher()
    for module in vars(admin).values():
        if not inspect.ismodule(module) or not module.__name__.startswith('app.handlers.admin.'):continue
        registrar=getattr(module,'register_handlers',None)
        if registrar:registrar(dp)
        elif module.__name__.endswith('.blacklist'):module.register_blacklist_handlers(dp)
        elif module.__name__.endswith('.welcome_text'):module.register_welcome_text_handlers(dp)
        elif module.__name__.endswith('.bulk_ban'):module.register_bulk_ban_handlers(dp)
    callbacks=set();html_errors=[]
    def collect(keyboard):
        for row in keyboard.inline_keyboard:
            for b in row:
                if b.callback_data:callbacks.add(b.callback_data)
    for name,f in vars(keyboards).items():
        if name.startswith('get_admin_') and callable(f) and all(p.default!=inspect.Parameter.empty for p in inspect.signature(f).parameters.values()):
            collect(f())
    collect(ui._build_groups_keyboard())
    for category,label,count in svc.get_categories():
        # A real group is unnecessary for rendering; use the existing fallback.
        for definition in svc.get_settings_for_category(category):
            key=definition.key
            text=ui._render_setting_text(key)
            v=Validator();v.feed(text)
            if v.errors or v.stack:html_errors.append((key,v.errors,v.stack))
            collect(ui._build_setting_keyboard(key,'core',1,1))
    for section in ['trial','core','periods','period_options','extra','traffic','traffic_options']:
        _,keyboard=pricing._build_section(section,'ru');collect(keyboard)
    unrouted=[];too_long=[]
    user=types.User(id=42,is_bot=False,first_name='Audit')
    observers=[r.callback_query for r in dp.chain_tail]
    for data in callbacks:
        if len(data.encode())>64:too_long.append(data)
        if data in {'back_to_menu','admin_panel'}:continue
        event=types.CallbackQuery(id='audit',from_user=user,chat_instance='audit',data=data)
        found=False
        for observer in observers:
            for handler in observer.handlers:
                result,_=await handler.check(event,state=AsyncMock())
                if result:found=True;break
            if found:break
        if not found:unrouted.append(data)
    print('Audited settings:',len(svc._definitions),'callbacks:',len(callbacks))
    assert html_errors==[],str(html_errors)
    assert too_long==[],str(too_long)
    assert unrouted==[],str(unrouted)
