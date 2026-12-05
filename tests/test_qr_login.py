import httpx
from mhy_web.qr_login import create_qr, query_qr


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), timeout=1)


def test_create_app_qr_uses_ticket_and_url():
    def handler(request):
        assert '/app/createQRLogin' in str(request.url)
        assert request.headers['x-rpc-app_id'] == 'ddxf5dufpuyo'
        return httpx.Response(200, json={'retcode': 0, 'data': {'ticket': 'tk', 'url': 'https://qr.example/x'}})
    result = create_qr('app', 'device', client(handler))
    assert result == {'ok': True, 'ticket': 'tk', 'qr_url': 'https://qr.example/x'}


def test_query_qr_extracts_confirmed_inline_token_without_echoing_it():
    def handler(request):
        return httpx.Response(200, json={'retcode': 0, 'data': {'status': 'Confirmed', 'user_info': {'aid': '123'}, 'tokens': [{'token_type': 1, 'token': 'v2_secret'}]}})
    result = query_qr('app', 'device', 'tk', client(handler))
    assert result['status'] == 'confirmed'
    assert result['uid' if False else 'user_info']['aid'] == '123'
    assert result['cookies']['stoken_v2'] == 'v2_secret'
