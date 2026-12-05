"""Passport QR login client. Network side effects are isolated here for testability."""
from __future__ import annotations
import hashlib
import json
import random
import string
import time
import uuid

import httpx

PASSPORT_CN='https://passport-api.mihoyo.com'
PASSPORT_WEB='https://passport-api.miyoushe.com'
APP_VERSION='2.97.0'

def new_device_id(): return str(uuid.uuid4())

def headers(device_id:str, flow:str):
    h={'Accept':'application/json, text/plain, */*','Content-Type':'application/json','x-rpc-app_version':APP_VERSION,'x-rpc-device_id':device_id,'x-rpc-channel':'miyousheluodi','x-rpc-sys_version':'12'}
    if flow=='app': return h|{'User-Agent':'HYPContainer/1.3.3.182','x-rpc-app_id':'ddxf5dufpuyo','x-rpc-client_type':'3'}
    if flow=='app_bbs': return h|{'User-Agent':'okhttp/4.9.3','x-rpc-app_id':'bll8iq97cem8','x-rpc-client_type':'2','x-rpc-game_biz':'bbs_cn'}
    return h|{'User-Agent':f'okhttp/4.9.3','x-rpc-app_id':'bll8iq97cem8','x-rpc-client_type':'4'}

def endpoint_flow(flow:str): return 'app' if flow in {'app','app_bbs'} else flow

def base(flow:str): return PASSPORT_CN if endpoint_flow(flow)=='app' else PASSPORT_WEB

def create_qr(flow:str, device_id:str, client:httpx.Client|None=None):
    close=client is None; client=client or httpx.Client(timeout=15)
    try:
        r=client.post(f'{base(flow)}/account/ma-cn-passport/{endpoint_flow(flow)}/createQRLogin',headers=headers(device_id,flow),json={})
        j=r.json(); data=j.get('data') or {}
        if j.get('retcode')!=0: return {'ok':False,'message':j.get('message','二维码创建失败'),'retcode':j.get('retcode')}
        return {'ok':True,'ticket':data.get('ticket',''),'qr_url':data.get('url','')}
    finally:
        if close: client.close()

def query_qr(flow:str,device_id:str,ticket:str,client:httpx.Client|None=None):
    close=client is None; client=client or httpx.Client(timeout=15)
    try:
        path=f'/account/ma-cn-passport/{endpoint_flow(flow)}/queryQRLoginStatus'
        r=client.post(f'{base(flow)}{path}?ticket={ticket}',headers=headers(device_id,flow),json={'ticket':ticket})
        j=r.json(); data=j.get('data') or {}; raw=str(data.get('status','')).lower()
        status='pending'
        if j.get('retcode') in (-3501,-3505) or raw=='expired': status='expired'
        elif 'scanned' in raw: status='scanned'
        elif raw=='confirmed': status='confirmed'
        elif j.get('retcode')!=0: status='error'
        cookies={}
        for line in r.headers.get_list('set-cookie'):
            first=line.split(';',1)[0]
            if '=' in first:
                k,v=first.split('=',1); cookies[k]=v
        for token in data.get('tokens') or []:
            if isinstance(token,dict) and token.get('token'):
                typ=token.get('token_type'); name={1:'stoken',2:'ltoken',4:'cookie_token'}.get(typ)
                if name: cookies[name+('_v2' if str(token['token']).startswith('v2_') else '')]=token['token']
        return {'status':status,'retcode':j.get('retcode'),'message':j.get('message',''),'cookies':cookies,'user_info':data.get('user_info') or {}}
    finally:
        if close: client.close()


BBS_VERSION='2.117.0'
PASSPORT_VERSION='2.44.0'
PASSPORT_SALT='JwYDpKvLj6MrMqqYU6jTKF17KNO2PXoS'
EXCHANGE_URL=f'{PASSPORT_CN}/account/ma-cn-session/app/exchange'


def exchange_token(stoken:str,mid:str,target:int,device_id:str,client:httpx.Client|None=None):
    """Exchange a v2 stoken for ltoken (2) or cookie_token (4)."""
    body=json.dumps({'dst_token_type':target,'src_token':{'token':stoken,'token_type':1},'mid':mid},separators=(',',':'))
    timestamp=str(int(time.time()))
    nonce=''.join(random.sample(string.ascii_lowercase+string.digits,6))
    # codeql[py/weak-sensitive-data-hashing] passport 协议固定 DS 签名算法；不是密码存储或安全完整性保护
    digest=hashlib.md5(f'salt={PASSPORT_SALT}&t={timestamp}&r={nonce}&b={body}&q='.encode(), usedforsecurity=False).hexdigest()
    req_headers={
        'accept':'application/json','content-type':'application/json','DS':f'{timestamp},{nonce},{digest}',
        'x-rpc-app_id':'bll8iq97cem8','x-rpc-client_type':'2','x-rpc-app_version':BBS_VERSION,
        'x-rpc-game_biz':'bbs_cn','x-rpc-sys_version':'12','x-rpc-sdk_version':PASSPORT_VERSION,
        'x-rpc-account_version':PASSPORT_VERSION,'x-rpc-lifecycle_id':str(uuid.uuid4()),
        'x-rpc-device_id':device_id,'x-rpc-device_name':'Xiaomi MI 6','x-rpc-device_model':'Mi 6',
        'User-Agent':'okhttp/4.9.3',
    }
    close=client is None; client=client or httpx.Client(timeout=15)
    try:
        r=client.post(EXCHANGE_URL,headers=req_headers,content=body.encode('utf-8'))
        data=r.json()
        if data.get('retcode')!=0:
            return {'ok':False,'retcode':data.get('retcode'),'message':data.get('message','exchange failed')}
        token=(data.get('data') or {}).get('token') or {}
        if not token.get('token'):
            return {'ok':False,'retcode':-1,'message':'exchange response missing token'}
        return {'ok':True,'token':token['token']}
    except (httpx.HTTPError, ValueError) as exc:
        return {'ok':False,'retcode':-1,'message':exc.__class__.__name__}
    finally:
        if close: client.close()


def sync_cookie_aliases(cookies:dict):
    for v2,v1 in (('ltoken_v2','ltoken'),('ltuid_v2','ltuid'),('account_id_v2','account_id'),('cookie_token_v2','cookie_token')):
        if cookies.get(v2): cookies[v1]=cookies[v2]


def complete_cookies(cookies:dict,user_info:dict,device_id:str,client:httpx.Client|None=None):
    """Best-effort completion of an app-QR stoken into ltoken/cookie_token.

    Returns (cookies, errors). Errors are safe class/retcode summaries and never contain tokens.
    """
    result=dict(cookies); errors=[]
    stoken=result.get('stoken_v2') or result.get('stoken') or ''
    mid=str(user_info.get('mid') or result.get('ltmid_v2') or result.get('account_mid_v2') or result.get('mid') or '')
    uid=str(user_info.get('aid') or user_info.get('uid') or result.get('ltuid_v2') or result.get('account_id_v2') or '')
    if not stoken or not mid:
        return result,['missing stoken or mid']
    if not result.get('ltoken_v2') and not result.get('ltoken'):
        exchange=exchange_token(stoken,mid,2,device_id,client=client)
        if exchange.get('ok'):
            result['ltoken_v2']=exchange['token']; result['ltuid_v2']=uid; result['ltmid_v2']=mid
        else:
            errors.append(f"ltoken exchange failed retcode={exchange.get('retcode')}")
    if not result.get('cookie_token_v2') and not result.get('cookie_token'):
        exchange=exchange_token(stoken,mid,4,device_id,client=client)
        if exchange.get('ok'):
            result['cookie_token_v2']=exchange['token']; result['account_id_v2']=uid; result['account_mid_v2']=mid
        else:
            errors.append(f"cookie_token exchange failed retcode={exchange.get('retcode')}")
    sync_cookie_aliases(result)
    return result,errors


_COOKIE_ORDER=('ltoken','ltuid','account_id','cookie_token','login_ticket','ltoken_v2','ltuid_v2','ltmid_v2','cookie_token_v2','account_id_v2','account_mid_v2')
def format_cookie(cookies:dict):
    keys=[k for k in _COOKIE_ORDER if cookies.get(k)]+[k for k in cookies if k not in _COOKIE_ORDER and cookies[k] and k not in {'stoken','stoken_v2'}]
    return ';'.join(f'{k}={cookies[k]}' for k in keys)+';'
