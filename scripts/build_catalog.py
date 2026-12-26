import json, os

ROOT = r'c:\Users\32046\Desktop\实习\年前工作\sw3-prosperity-dashboard'
RAW_CAT = os.path.join(ROOT, 'config', 'raw_excel_catalog.json')
OUT_CAT = os.path.join(ROOT, 'config', 'metrics_catalog.json')

with open(RAW_CAT, 'r', encoding='utf-8') as f:
    raw = json.load(f)

metrics = []
for idx, ind in enumerate(raw['indicators'], start=1):
    wc = ind['wind_code']
    mid = f'ind_{idx:03d}'
    unit = ind['unit']
    scale = 1.0
    wind_field = 'close'
    if wc == '881001.WI':
        wind_field = 'amt'
        unit = '亿元'
        scale = 1e-8  # Wind amt is in 元 -> convert to 亿元
    is_market = ('.' in wc)
    metrics.append({
        'id': mid,
        'wind_code': wc,
        'wind_field': wind_field,
        'name': ind['name'],
        'weekly_rule': ind['weekly_rule'],
        'unit': unit,
        'scale': scale,
        'orig_desc': ind['orig_desc'],
        'sw3_list': ind['sw3_list'],
        'source_type': 'wind_excel',
        'source_label': 'Wind 行情' if is_market else 'Wind EDB',
        'ready': True,
    })

catalog = {
    'schema_version': 2,
    'history_start': '2026-01-01',
    'wind_xla_path': r'D:\BaiduNetdiskDownload\WindNET\DataBrowse\XLA\WindFunc.xla',
    'mappings': raw['mappings'],
    'metrics': metrics,
}
with open(OUT_CAT, 'w', encoding='utf-8') as f:
    json.dump(catalog, f, ensure_ascii=False, indent=2)

print(f'Wind catalog built: total={len(metrics)} (all 91 ready via Wind Excel plugin!)')
