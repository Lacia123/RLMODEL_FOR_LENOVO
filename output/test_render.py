import urllib.request, json, base64, os
os.environ['no_proxy'] = 'localhost,127.0.0.1'

with open(r'c:\songql\songql2\Lenovo_rlmodel\output\test1_psuip.md', 'r', encoding='utf-8') as f:
    md = f.read()

data = json.dumps({'markdown': md, 'takeScreenshot': True}).encode('utf-8')
req = urllib.request.Request('http://localhost:3001/api/markdown-evaluate', 
    headers={'Content-Type': 'application/json'}, data=data, method='POST')

with urllib.request.urlopen(req, timeout=120) as resp:
    resp_data = json.loads(resp.read().decode('utf-8'))
    
score = resp_data['score']
ec = score['categories']['spaceUtilization']['details']['elementsCount']
ur = score['categories']['spaceUtilization']['details']['utilizationRatio']
aw = score['categories']['spaceUtilization']['details']['actualWidth']
ah = score['categories']['spaceUtilization']['details']['actualHeight']
sc = score['score']
print(f'elements={ec} utilRatio={ur} score={sc} size={aw}x{ah}')

b64 = resp_data.get('base64Image','')
if b64:
    if b64.startswith('data:'):
        b64 = b64.split(',',1)[1]
    img_bytes = base64.b64decode(b64)
    with open(r'c:\songql\songql2\Lenovo_rlmodel\output\test1_py.png', 'wb') as f:
        f.write(img_bytes)
    print(f'Saved {len(img_bytes)} bytes')
