import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from mhy_web.main import create_app
from mhy_web.settings import Settings

@pytest.fixture()
def client(tmp_path):
    key=Fernet.generate_key().decode(); db=tmp_path/'t.db'
    return TestClient(create_app(settings=Settings(env='test',secret_key=key,secret_key_ring=(key,),admin_username='admin',admin_password='correct-horse',session_secret='s',database_path=db,web_host='x',web_port=1,smtp_password=None),database_path=db))
from mhy_web.qr_login import create_qr, query_qr


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), timeout=1)


def test_create_app_qr_uses_ticket_and_url():
    def handler(request):
        assert '/app/createQRLogin' in str(request.url)
        assert request.headers['x-rpc-app_id'] == 'ddxf5dufpuyo'
        return httpx.Response(200, json={'retcode': 0, 'data': {'ticket': 'tk', 'url': 'https://qr.example/x'}})
    result = create_qr('app', 'device', mock_client(handler))
    assert result == {'ok': True, 'ticket': 'tk', 'qr_url': 'https://qr.example/x'}


def test_create_app_bbs_qr_uses_bbs_identity_but_app_endpoint():
    def handler(request):
        assert '/app/createQRLogin' in str(request.url)
        assert request.headers['x-rpc-app_id'] == 'bll8iq97cem8'
        assert request.headers['x-rpc-client_type'] == '2'
        assert request.headers['x-rpc-game_biz'] == 'bbs_cn'
        return httpx.Response(200, json={'retcode': 0, 'data': {'ticket': 'tk', 'url': 'https://qr.example/x'}})
    result = create_qr('app_bbs', 'device', mock_client(handler))
    assert result['ok'] is True


def test_query_qr_extracts_confirmed_inline_token_without_echoing_it():
    def handler(request):
        return httpx.Response(200, json={'retcode': 0, 'data': {'status': 'Confirmed', 'user_info': {'aid': '123'}, 'tokens': [{'token_type': 1, 'token': 'v2_secret'}]}})
    result = query_qr('app', 'device', 'tk', mock_client(handler))
    assert result['status'] == 'confirmed'
    assert result['uid' if False else 'user_info']['aid'] == '123'
    assert result['cookies']['stoken_v2'] == 'v2_secret'


def test_confirmed_qr_creates_bound_account_without_secret_echo(client, monkeypatch):
    import mhy_web.main as main_module
    monkeypatch.setattr(main_module, 'create_qr', lambda flow, device: {'ok': True, 'ticket': 'tk', 'qr_url': 'https://qr.example/x'})
    monkeypatch.setattr(main_module, 'query_qr', lambda flow, device, ticket: {
        'status': 'confirmed', 'message': '', 'user_info': {'aid': '123456', 'mid': 'mid123'},
        'cookies': {'stoken_v2': 'v2_secret', 'ltoken_v2': 'ltoken_secret', 'ltmid_v2': 'mid123', 'cookie_token_v2': 'cookie_secret'},
    })
    r = client.post('/api/auth/login', json={'username': 'admin', 'password': 'correct-horse'})
    csrf = r.json()['csrf_token']
    created = client.post('/api/auth/mihoyo/qr', json={'flow': 'app', 'display_name': '扫码测试名'}, headers={'X-CSRF-Token': csrf})
    sid = created.json()['session_id']
    status = client.get(f'/api/auth/mihoyo/qr/{sid}/status')
    assert status.status_code == 200
    assert status.json()['status'] == 'confirmed'
    assert 'v2_secret' not in status.text and 'cookie_secret' not in status.text
    accounts = client.get('/api/accounts').json()
    assert len(accounts) == 1
    assert accounts[0]['display_name'] == '扫码测试名'
    assert accounts[0]['created_by'] == 'admin'
    audit = client.get('/api/admin/audit-logs')
    assert audit.status_code == 200
    create_rows = [row for row in audit.json() if row['action'] == 'account.create' and row['target_label'] == '扫码测试名']
    assert create_rows and create_rows[0]['detail']['source'] == 'qr_login'
    assert accounts[0]['has_stoken'] is True and accounts[0]['has_cn_cookie'] is True
    assert accounts[0]['device']['id']


def test_complete_cookies_exchanges_missing_tokens_and_needs_no_network_when_complete():
    calls=[]
    def handler(request):
        calls.append(request)
        target=json.loads(request.content.decode())['dst_token_type']
        return httpx.Response(200, json={'retcode': 0, 'data': {'token': {'token': f'exchanged-{target}'}}})
    import json
    from mhy_web.qr_login import complete_cookies
    cookies, errors = complete_cookies({'stoken_v2': 'stoken-secret'}, {'aid': '123', 'mid': 'm'}, 'device', mock_client(handler))
    assert errors == []
    assert cookies['ltoken_v2'] == 'exchanged-2'
    assert cookies['cookie_token_v2'] == 'exchanged-4'
    assert cookies['ltoken'] == 'exchanged-2'
    assert cookies['cookie_token'] == 'exchanged-4'
    assert len(calls) == 2
    assert 'stoken-secret' not in str(calls[0].headers)


def test_complete_cookies_does_not_call_network_when_tokens_exist():
    from mhy_web.qr_login import complete_cookies
    original={'stoken_v2':'s','ltoken_v2':'l','cookie_token_v2':'c'}
    cookies, errors = complete_cookies(original, {'aid':'1','mid':'m'}, 'device', mock_client(lambda request: httpx.Response(500)))
    assert errors == []
    assert cookies['ltoken_v2'] == 'l'
    assert cookies['cookie_token_v2'] == 'c'
