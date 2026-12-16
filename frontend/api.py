import os, requests
from pathlib import Path
from dotenv import load_dotenv
ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/'.env')
BASE=os.getenv('BACKEND_URL','http://localhost:8000').rstrip('/')
def request(method,path,token=None,**kwargs):
    headers=kwargs.pop('headers',{})
    if token: headers['Authorization']=f'Bearer {token}'
    try:
        r=requests.request(method,BASE+path,headers=headers,timeout=60,**kwargs)
        if not r.ok:
            try: detail=r.json().get('detail',r.text)
            except Exception: detail=r.text
            raise RuntimeError(str(detail))
        return r.json() if r.content else {}
    except requests.RequestException as e:
        raise RuntimeError(f'Cannot reach backend at {BASE}. Start FastAPI first. Details: {e}')
