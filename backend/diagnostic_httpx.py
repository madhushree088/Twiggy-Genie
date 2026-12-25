import sys
print('Python:', sys.version, flush=True)
import importlib.metadata as md
for package in ('fastapi', 'starlette', 'httpx', 'anyio', 'pytest', 'pytest-asyncio'):
    try:
        print(f'{package}: {md.version(package)}', flush=True)
    except md.PackageNotFoundError:
        print(f'{package}: NOT INSTALLED', flush=True)
print('before import FastAPI', flush=True)
from fastapi import FastAPI
print('after import FastAPI', flush=True)
import httpx
print('after import HTTPX', flush=True)
app = FastAPI()
print('after create minimal FastAPI app', flush=True)
@app.get('/')
async def root():
    return {'ok': True}
print('after register GET route', flush=True)
transport = httpx.ASGITransport(app=app)
print('after create ASGITransport', flush=True)
import asyncio
async def main():
    async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
        print('after create AsyncClient', flush=True)
        response = await client.get('/')
        print('after send GET /', flush=True)
        print('response status:', response.status_code, flush=True)
        print('response body:', response.text, flush=True)
asyncio.run(main())
print('script complete', flush=True)
