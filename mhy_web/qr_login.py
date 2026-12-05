"""Passport QR login client. Network side effects are isolated here for testability."""
from __future__ import annotations
import uuid
import httpx

PASSPORT_CN='https://passport-api.mihoyo.com'
PASSPORT_WEB='https://passport-api.miyoushe.com'
APP_VERSION='2.97.0'

def new_device_id(): return str(uuid.uuid4())

def headers(device_id:str, flow:str):
    h={'Accept':'application/json, text/plain, */*','Content-Type':'application/json','x-rpc-app_version':APP_VERSION,'x-rpc-device_id':device_id,'x-rpc-channel':'miyousheluodi','x-rpc-sys_version':'12'}
    if flow=='app': return h|{'User-Agent':'HYPContainer/1.3.3.182','x-rpc-app_id':'ddxf5dufpuyo','x-rpc-client_type':'3'}
    return h|{'User-Agent':f'okhttp/4.9.3','x-rpc-app_id':'bll8iq97cem8','x-rpc-client_type':'4'}

def base(flow:str): return PASSPORT_CN if flow=='app' else PASSPORT_WEB

def create_qr(flow:str, device_id:str, client:httpx.Client|None=None):
    close=client is None; client=client or httpx.Client(timeout=15)
    try:
        r=client.post(f'{base(flow)}/account/ma-cn-passport/{flow}/createQRLogin',headers=headers(device_id,flow),json={})
        j=r.json(); data=j.get('data') or {}
        if j.get('retcode')!=0: return {'ok':False,'message':j.get('message','二维码创建失败'),'retcode':j.get('retcode')}
        return {'ok':True,'ticket':data.get('ticket',''),'qr_url':data.get('url','')}
    finally:
        if close: client.close()

def query_qr(flow:str,device_id:str,ticket:str,client:httpx.Client|None=None):
    close=client is None; client=client or httpx.Client(timeout=15)
    try:
        path=f'/account/ma-cn-passport/{flow}/queryQRLoginStatus'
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
