#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - 数据抓取模块
支持两种 iFinD 取数模式：
  1. --mode ifindpy : 命令行交互式登录 iFinD 账号（不保存明文密码），调用 THS_HQ / THS_EDB
  2. --mode excel   : 复用本机已登录的 iFinD 终端与 ThsFunc.xla 插件（免输密码，适合本机行情补全）
所有原始序列增量缓存至 data/raw/raw_series.json，避免重复消耗额度。
"""
import argparse
import csv
import datetime
import getpass
import json
import os
import re
import time
import requests

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(PROJECT_ROOT, 'config', 'metrics_catalog.json')
EDB_CSV_PATH = os.path.join(PROJECT_ROOT, 'config', 'edb_mapping.csv')
RAW_CACHE_PATH = os.path.join(PROJECT_ROOT, 'data', 'raw', 'raw_series.json')


def load_catalog_with_edb():
    with open(CATALOG_PATH, 'r', encoding='utf-8') as f:
        catalog = json.load(f)
    # Merge any user-filled ifind_edb_id from config/edb_mapping.csv
    edb_ids = {}
    if os.path.exists(EDB_CSV_PATH):
        with open(EDB_CSV_PATH, 'r', encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                eid = (row.get('ifind_edb_id') or '').strip()
                if eid:
                    edb_ids[row['id'].strip()] = eid
    for m in catalog['metrics']:
        if m['source_type'] == 'ifind_edb' and m['id'] in edb_ids:
            m['ifind_edb_id'] = edb_ids[m['id']]
            m['source_label'] = 'iFinD EDB'
            m['ready'] = True
    return catalog


def load_raw_cache():
    if os.path.exists(RAW_CACHE_PATH):
        with open(RAW_CACHE_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {'series': {}, 'updated_at': None}


def save_raw_cache(cache):
    os.makedirs(os.path.dirname(RAW_CACHE_PATH), exist_ok=True)
    cache['updated_at'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    tmp = RAW_CACHE_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    os.replace(tmp, RAW_CACHE_PATH)


def merge_points(existing_pts, new_pts):
    """Merge [date, value] points idempotently without duplicates, sorted ascending."""
    mp = {d: v for d, v in existing_pts if d and v is not None}
    for d, v in new_pts:
        if d and isinstance(v, (int, float)):
            mp[d] = float(v)
    return [[d, mp[d]] for d in sorted(mp.keys())]


def get_fetch_start(existing_pts, history_start, lookback_days=14):
    """Incremental start date: overlap last 14 days to catch any revisions/missed days."""
    if not existing_pts:
        return history_start
    last_d = existing_pts[-1][0]
    dt = datetime.date.fromisoformat(last_d) - datetime.timedelta(days=lookback_days)
    start_dt = max(datetime.date.fromisoformat(history_start), dt)
    return start_dt.isoformat()


def fetch_sina_futures(metrics, cache, history_start, end_date):
    headers = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://finance.sina.com.cn'}
    sina_metrics = [m for m in metrics if m['source_type'] == 'sina_futures']
    ok = 0
    for m in sina_metrics:
        sym = m['sina_symbol']
        try:
            r = requests.get(
                f'https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var/GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={sym}',
                headers=headers, timeout=12
            )
            pairs = re.findall(r'"date":"(\d{4}-\d{2}-\d{2})"[^\}]+?"close":"([\d\.]+)"', r.text)
            pts = [[d, float(v)] for d, v in pairs if history_start <= d <= end_date]
            old = cache['series'].get(m['id'], {}).get('points', [])
            merged = merge_points(old, pts)
            cache['series'][m['id']] = {
                'source': m['source_label'],
                'code': sym,
                'points': merged,
                'status': 'ok' if merged else 'empty',
                'last_fetched': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            }
            if merged:
                ok += 1
        except Exception as e:
            print(f"  [WARN] Sina {m['name']} ({sym}) failed: {e}")
    print(f"[Sina Global Futures] OK={ok}/{len(sina_metrics)}")


def fetch_via_ifindpy(metrics, cache, history_start, end_date):
    import iFinDPy as ths
    print("\n=== 登录同花顺 iFinD 账号（密码不回显、绝不落盘保存）===")
    user = input("iFinD 账号: ").strip()
    pwd = getpass.getpass("iFinD 密码: ")
    ret = ths.THS_iFinDLogin(user, pwd)
    if ret not in (0, -201):  # -201 = already logged in
        raise RuntimeError(f"iFinD 登录失败，错误码: {ret}")
    print("iFinD 登录成功！开始增量拉取数据...")

    try:
        # 1. HQ metrics
        hq_metrics = [m for m in metrics if m['source_type'] == 'ifind_hq']
        hq_ok = 0
        for m in hq_metrics:
            old = cache['series'].get(m['id'], {}).get('points', [])
            st = get_fetch_start(old, history_start)
            res = ths.THS_HQ(m['ifind_code'], m['ifind_hq_field'], '', st, end_date)
            if res.errorcode == 0 and res.data is not None and not res.data.empty:
                df = res.data
                pts = []
                for _, row in df.iterrows():
                    d = str(row['time'])[:10]
                    v = row[m['ifind_hq_field']]
                    if v is not None and v == v:
                        pts.append([d, float(v) * m.get('scale', 1.0)])
                merged = merge_points(old, pts)
                cache['series'][m['id']] = {
                    'source': m['source_label'],
                    'code': m['ifind_code'],
                    'points': merged,
                    'status': 'ok',
                    'last_fetched': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                }
                hq_ok += 1
            else:
                print(f"  [WARN] THS_HQ {m['name']} ({m['ifind_code']}): err={res.errorcode} {res.errmsg}")
        print(f"[iFinDPy THS_HQ] OK={hq_ok}/{len(hq_metrics)}")

        # 2. EDB metrics (for all entries that have ifind_edb_id populated)
        edb_metrics = [m for m in metrics if m['source_type'] == 'ifind_edb' and m.get('ifind_edb_id')]
        edb_ok = 0
        for m in edb_metrics:
            old = cache['series'].get(m['id'], {}).get('points', [])
            st = get_fetch_start(old, history_start, lookback_days=28)
            eid = m['ifind_edb_id']
            res = ths.THS_EDB(eid, '', st, end_date)
            if res.errorcode == 0 and res.data is not None and not res.data.empty:
                df = res.data
                pts = []
                for _, row in df.iterrows():
                    d = str(row['time'])[:10]
                    v = row['value']
                    if v is not None and v == v:
                        pts.append([d, float(v) * m.get('scale', 1.0)])
                merged = merge_points(old, pts)
                cache['series'][m['id']] = {
                    'source': 'iFinD EDB',
                    'code': eid,
                    'points': merged,
                    'status': 'ok',
                    'last_fetched': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                }
                edb_ok += 1
            else:
                print(f"  [WARN] THS_EDB {m['name']} ({eid}): err={res.errorcode} {res.errmsg}")
        print(f"[iFinDPy THS_EDB] OK={edb_ok}/{len(edb_metrics)}")
    finally:
        ths.THS_iFinDLogout()
        print("已安全退出 iFinD 登录。")


def fetch_via_excel_plugin(metrics, cache, history_start, end_date):
    import win32com.client as win32
    hq_metrics = [m for m in metrics if m['source_type'] == 'ifind_hq']
    print(f"[iFinD Excel Plugin] Fetching {len(hq_metrics)} HQ indicators ({history_start} ~ {end_date})...")

    excel = win32.DispatchEx('Excel.Application')
    excel.Visible = True
    excel.DisplayAlerts = False
    ok_cnt = 0
    try:
        excel.Workbooks.Open(r'C:\iFinD\ThsFunc.xla')
        # Split into batches of 15 for fast & stable calculation
        for b_idx in range(0, len(hq_metrics), 15):
            batch = hq_metrics[b_idx:b_idx + 15]
            wb = excel.Workbooks.Add()
            ws = wb.Sheets(1)
            for i, m in enumerate(batch):
                old = cache['series'].get(m['id'], {}).get('points', [])
                st = get_fetch_start(old, history_start)
                col = 1 + i * 2
                col_l = ws.Cells(3, col).Address.replace('$', '').rstrip('3')
                col_r = ws.Cells(3, col + 1).Address.replace('$', '').rstrip('3')
                ws.Cells(3, col).Value = m['ifind_code']
                ws.Cells(3, col + 1).Value = m['ifind_xla_field']
                ws.Cells(1, col).Formula = (
                    f'=THS_DateSerial({col_l}3,{col_r}3,"{st}","{end_date}",'
                    f'"TimeSort=0,","block=history","rows=280","cols=1")'
                )
            excel.CalculateFullRebuild()
            time.sleep(14)

            for i, m in enumerate(batch):
                col = 1 + i * 2
                data = ws.Range(ws.Cells(5, col), ws.Cells(285, col + 1)).Value
                pts = []
                scale = m.get('scale', 1.0)
                for row in data:
                    dt, val = row
                    if dt is None:
                        break
                    if isinstance(val, (int, float)):
                        pts.append([str(dt)[:10], float(val) * scale])
                old = cache['series'].get(m['id'], {}).get('points', [])
                merged = merge_points(old, pts)
                if merged:
                    cache['series'][m['id']] = {
                        'source': m['source_label'],
                        'code': m['ifind_code'],
                        'points': merged,
                        'status': 'ok',
                        'last_fetched': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                    }
                    ok_cnt += 1
                else:
                    print(f"  [WARN] Empty result for {m['name']} ({m['ifind_code']})")
            wb.Close(False)
            print(f"  Batch {b_idx // 15 + 1} done (total OK so far: {ok_cnt})")
    finally:
        excel.Quit()
    print(f"[iFinD Excel Plugin] Finished OK={ok_cnt}/{len(hq_metrics)}")


def main():
    parser = argparse.ArgumentParser(description='Fetch SW3 prosperity raw data')
    parser.add_argument('--mode', choices=['ifindpy', 'excel', 'sina-only'], default='ifindpy')
    parser.add_argument('--end-date', default=datetime.date.today().isoformat())
    args = parser.parse_args()

    catalog = load_catalog_with_edb()
    cache = load_raw_cache()
    history_start = catalog.get('history_start', '2026-01-01')

    if args.mode == 'ifindpy':
        fetch_via_ifindpy(catalog['metrics'], cache, history_start, args.end_date)
    elif args.mode == 'excel':
        fetch_via_excel_plugin(catalog['metrics'], cache, history_start, args.end_date)

    fetch_sina_futures(catalog['metrics'], cache, history_start, args.end_date)
    save_raw_cache(cache)
    print(f"Raw cache saved: {RAW_CACHE_PATH} (total cached series: {len(cache['series'])})")


if __name__ == '__main__':
    main()
