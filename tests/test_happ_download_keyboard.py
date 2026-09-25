from app.keyboards.inline import (
    get_happ_cryptolink_keyboard,
    get_happ_download_link_keyboard,
    get_happ_download_platform_keyboard,
)


def test_happ_platform_choices_keep_subscription_id():
    keyboard = get_happ_download_platform_keyboard('ru', sub_id=42)

    assert [row[0].callback_data for row in keyboard.inline_keyboard] == [
        'happ_download_ios:42',
        'happ_download_android:42',
        'happ_download_macos:42',
        'happ_download_windows:42',
        'happ_download_close:42',
    ]


def test_happ_download_screen_has_store_and_connect_buttons():
    keyboard = get_happ_download_link_keyboard(
        'ru',
        'https://apps.apple.com/ru/app/happ-lite/id6799917773',
        connect_link='https://viperr.example/redirect?happ=crypt5',
        sub_id=42,
    )

    assert len(keyboard.inline_keyboard) == 3
    assert keyboard.inline_keyboard[0][0].text == '⬇️ Скачать приложение'
    assert keyboard.inline_keyboard[0][0].url == 'https://apps.apple.com/ru/app/happ-lite/id6799917773'
    assert keyboard.inline_keyboard[1][0].text == '🔗 Подключиться'
    assert keyboard.inline_keyboard[1][0].url == 'https://viperr.example/redirect?happ=crypt5'
    assert keyboard.inline_keyboard[2][0].callback_data == 'happ_download_back:42'


def test_happ_connect_screen_preserves_subscription_id_for_platform_choice():
    keyboard = get_happ_cryptolink_keyboard(
        'happ://crypt5/test',
        'ru',
        redirect_link='https://viperr.example/redirect?happ=crypt5',
        sub_id=42,
    )

    assert [keyboard.inline_keyboard[index][0].callback_data for index in range(1, 5)] == [
        'happ_download_ios:42',
        'happ_download_android:42',
        'happ_download_macos:42',
        'happ_download_windows:42',
    ]
