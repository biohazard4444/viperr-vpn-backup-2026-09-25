from app.webserver.unified_app import is_valid_happ_deep_link


def test_accepts_only_happ_encrypted_subscription_schemes():
    assert is_valid_happ_deep_link('happ://crypt4/abc_DEF-123')
    assert is_valid_happ_deep_link('happ://crypt5/a%2Fb%3D')
    assert not is_valid_happ_deep_link('https://example.com')
    assert not is_valid_happ_deep_link('happ://evil.example/open')
    assert not is_valid_happ_deep_link('happ://crypt5/<script>alert(1)</script>')
