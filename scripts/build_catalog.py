import json, csv, os

ROOT = r'c:\Users\32046\Desktop\实习\年前工作\sw3-prosperity-dashboard'
RAW_CAT = os.path.join(ROOT, 'config', 'raw_excel_catalog.json')
OUT_CAT = os.path.join(ROOT, 'config', 'metrics_catalog.json')
OUT_EDB_CSV = os.path.join(ROOT, 'config', 'edb_mapping.csv')

with open(RAW_CAT, 'r', encoding='utf-8') as f:
    raw = json.load(f)

# Verified iFinD HQ codes (38 domestic futures + 6 Nanhua indices + 1 All-A turnover = 45)
IFIND_HQ_MAP = {
    'S0031877': ('CU00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031874': ('AL00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031869': ('L00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'SI.GFE':   ('SI00.GFE', 'close', 'ths_close_price_future', 'iFinD'),
    'PS.GFE':   ('PS00.GFE', 'close', 'ths_close_price_future', 'iFinD'),
    'LC.GFE':   ('LC00.GFE', 'close', 'ths_close_price_future', 'iFinD'),
    'NI.SHF':   ('NI00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'AO.SHF':   ('AO00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031878': ('ZN00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031868': ('AU00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0179528': ('JM00.DCE', 'close', 'ths_close_price_future', 'iFinD'),
    'S0149294': ('J00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'S0186247': ('I00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'S0074728': ('RB00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0269046': ('SA00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'S0177554': ('FG00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031879': ('TA00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'PF.CZC':   ('PF00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'PX.CZC':   ('PX00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'UR.CZC':   ('UR00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031881': ('RU00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'BR.SHF':   ('BR00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031870': ('FU00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'EC.INE':   ('EC00.INE', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031865': ('M00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'S0031876': ('C00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'LH.DCE':   ('LH00.DCE', 'close', 'ths_close_price_future', 'iFinD'),
    '881001.WI':('883957.TI','amount','ths_trans_amt_index',    'iFinD(同花顺全A)'),
    'V.DCE':    ('V00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'SH.CZC':   ('SH00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031875': ('A00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'S0031866': ('P00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'S0031867': ('B00.DCE',  'close', 'ths_close_price_future', 'iFinD'),
    'S0031873': ('OI00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'PK.CZC':   ('PK00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'S0031871': ('CF00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'CY.CZC':   ('CY00.CZC', 'close', 'ths_close_price_future', 'iFinD'),
    'SN.SHF':   ('SN00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    'SP.SHF':   ('SP00.SHF', 'close', 'ths_close_price_future', 'iFinD'),
    # 6 Nanhua Commodity Indices
    'S0200869': ('NHPBI.SL', 'close', 'ths_close_price_index',  'iFinD'),
    'S0200875': ('NHJMI.SL', 'close', 'ths_close_price_index',  'iFinD'),
    'S0200868': ('NHCKI.SL', 'close', 'ths_close_price_index',  'iFinD'),
    'S0200872': ('NHFGI.SL', 'close', 'ths_close_price_index',  'iFinD'),
    'S0200874': ('NHRMI.SL', 'close', 'ths_close_price_index',  'iFinD'),
    'S0200871': ('NHAGI.SL', 'close', 'ths_close_price_index',  'iFinD'),
}

# Verified 9 Foreign Futures via Sina Global Futures (fallback when iFinD account lacks foreign futures license)
SINA_FUT_MAP = {
    'S0147008': ('NID', '新浪外盘期货(LME)'),
    'S0147010': ('CAD', '新浪外盘期货(LME)'),
    'S0147007': ('AHD', '新浪外盘期货(LME)'),
    'S0029758': ('ZSD', '新浪外盘期货(LME)'),
    'S0147009': ('PBD', '新浪外盘期货(LME)'),
    'S0029766': ('SND', '新浪外盘期货(LME)'),
    'S0069669': ('GC',  '新浪外盘期货(COMEX)'),
    'S0069670': ('SI',  '新浪外盘期货(COMEX)'),
    'S0031525': ('OIL', '新浪外盘期货(ICE)'),
}

# Build enriched catalog
metrics = []
edb_rows = []
for idx, ind in enumerate(raw['indicators'], start=1):
    wc = ind['wind_code']
    mid = f'ind_{idx:03d}'
    unit = ind['unit'] or ('亿元' if wc == '881001.WI' else '')
    scale = 1e-8 if wc == '881001.WI' else 1.0  # Convert All-A turnover 元 -> 亿元
    if wc == '881001.WI':
        unit = '亿元'
    item = {
        'id': mid,
        'wind_code': wc,
        'name': ind['name'],
        'weekly_rule': ind['weekly_rule'],
        'unit': unit,
        'scale': scale,
        'orig_desc': ind['orig_desc'],
        'sw3_list': ind['sw3_list'],
    }
    if wc in IFIND_HQ_MAP:
        ic, hq_fld, xla_fld, src = IFIND_HQ_MAP[wc]
        item.update({
            'source_type': 'ifind_hq',
            'ifind_code': ic,
            'ifind_hq_field': hq_fld,
            'ifind_xla_field': xla_fld,
            'source_label': src,
            'ready': True,
        })
    elif wc in SINA_FUT_MAP:
        sc, src = SINA_FUT_MAP[wc]
        item.update({
            'source_type': 'sina_futures',
            'sina_symbol': sc,
            'source_label': src,
            'ready': True,
        })
    else:
        item.update({
            'source_type': 'ifind_edb',
            'ifind_edb_id': '',
            'source_label': 'iFinD EDB（待补ID）',
            'ready': False,
        })
        edb_rows.append({
            'id': mid,
            'wind_code': wc,
            'name': ind['name'],
            'weekly_rule': ind['weekly_rule'],
            'unit': unit,
            'orig_desc': ind['orig_desc'],
            'ifind_edb_id': '',
            'sw3_sample': ind['sw3_list'][0] if ind['sw3_list'] else '',
        })
    metrics.append(item)

catalog = {
    'schema_version': 1,
    'history_start': '2026-01-01',
    'mappings': raw['mappings'],
    'metrics': metrics,
}
with open(OUT_CAT, 'w', encoding='utf-8') as f:
    json.dump(catalog, f, ensure_ascii=False, indent=2)

with open(OUT_EDB_CSV, 'w', encoding='utf-8-sig', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=['id', 'wind_code', 'name', 'weekly_rule', 'unit', 'orig_desc', 'ifind_edb_id', 'sw3_sample'])
    writer.writeheader()
    writer.writerows(edb_rows)

ready_cnt = sum(1 for m in metrics if m['ready'])
print(f'Catalog built: total={len(metrics)}, ready={ready_cnt}, pending_edb={len(edb_rows)}')
print('Saved:', OUT_CAT)
print('Saved:', OUT_EDB_CSV)
