#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - Wind Excel 插件增量取数引擎
主链路（--mode wind，默认）：
  复用本机已登录的 Wind 终端与 WindFunc.xla 插件，通过 Excel COM 调用 =WSD(...) 批量增量拉取全部 91 个原汁原味 Wind 指标。
  所有原始观测序列增量缓存于 data/raw/raw_series_wind.json，每周日仅拉取最近 21 天（原生周度拉近 35 天）并幂等合并，最大限度节省 Wind EDB 额度。
"""
import argparse
import datetime
import json
import os
import time

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(PROJECT_ROOT, 'config', 'metrics_catalog.json')
RAW_CACHE_PATH = os.path.join(PROJECT_ROOT, 'data', 'raw', 'raw_series_wind.json')


def load_catalog():
    with open(CATALOG_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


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
    """Merge [YYYY-MM-DD, float] idempotently, sorted ascending."""
    mp = {d: v for d, v in existing_pts if d and v is not None}
    for d, v in new_pts:
        if d and isinstance(v, (int, float)):
            mp[d] = float(v)
    return [[d, mp[d]] for d in sorted(mp.keys())]


def get_fetch_start(existing_pts, history_start, weekly_rule):
    if not existing_pts:
        return history_start
    lookback = 35 if weekly_rule in ('原生周度', '当周日均') else 21
    last_d = existing_pts[-1][0]
    dt = datetime.date.fromisoformat(last_d) - datetime.timedelta(days=lookback)
    start_dt = max(datetime.date.fromisoformat(history_start), dt)
    return start_dt.isoformat()


def parse_date_cell(val):
    if val is None:
        return None
    s = str(val).strip()
    if len(s) >= 10 and s[4] == '-' and s[7] == '-':
        return s[:10]
    if len(s) >= 10 and s[4] == '/' and s[7] == '/':
        return s[:10].replace('/', '-')
    return None


def fetch_via_wind_excel(catalog, cache, end_date, full_refresh=False, silent=False):
    import win32com.client as win32

    xla_path = catalog.get('wind_xla_path', r'D:\BaiduNetdiskDownload\WindNET\DataBrowse\XLA\WindFunc.xla')
    if not os.path.exists(xla_path):
        raise FileNotFoundError(f'未找到 Wind Excel 插件文件: {xla_path}，请确认 Wind 终端已安装。')

    metrics = catalog['metrics']
    history_start = catalog.get('history_start', '2026-01-01')
    print(f'[Wind Excel Plugin] 准备拉取 {len(metrics)} 个 Wind 指标 (区间截至 {end_date}, silent={silent})...')

    excel = win32.DispatchEx('Excel.Application')
    excel.Visible = not silent
    excel.DisplayAlerts = False
    try:
        excel.ScreenUpdating = not silent
    except Exception:
        pass
    ok_cnt = 0
    live_fetched_cnt = 0
    empty_list = []
    try:
        excel.Workbooks.Open(xla_path)
        batch_size = 15
        for b_idx in range(0, len(metrics), batch_size):
            batch = metrics[b_idx:b_idx + batch_size]
            wb = excel.Workbooks.Add()
            try:
                ws = wb.Sheets(1)

                for i, m in enumerate(batch):
                    old = [] if full_refresh else cache['series'].get(m['id'], {}).get('points', [])
                    st = get_fetch_start(old, history_start, m['weekly_rule'])
                    col = 1 + i * 2
                    wc = m['wind_code']
                    fld = m.get('wind_field', 'close')
                    # Use WSD with Blank fill for EDB/weekly so we only capture actual observation dates (no fake forward-fill!)
                    opt = 'Fill=Blank' if '.' not in wc else ''
                    ws.Cells(1, col).Formula = f'=WSD("{wc}","{fld}","{st}","{end_date}","{opt}")'

                excel.CalculateFullRebuild()
                # Wait briefly for all formulas in batch to settle (no Fetching... or error placeholders)
                for _ in range(15):
                    time.sleep(1)
                    still_fetching = False
                    for i in range(len(batch)):
                        v0 = ws.Cells(1, 1 + i * 2).Value
                        if isinstance(v0, str) and ('fetch' in v0.lower() or 'loading' in v0.lower() or '正在' in v0):
                            still_fetching = True
                            break
                    if not still_fetching:
                        break

                for i, m in enumerate(batch):
                    col = 1 + i * 2
                    data = ws.Range(ws.Cells(1, col), ws.Cells(380, col + 1)).Value
                    pts = []
                    scale = m.get('scale', 1.0)
                    for row in data:
                        dt_raw, val = row
                        d_str = parse_date_cell(dt_raw)
                        if not d_str:
                            if pts:
                                break
                            continue
                        if isinstance(val, (int, float)) and val != -2146826273 and val != -2146826246:
                            pts.append([d_str, float(val) * scale])

                    if pts:
                        live_fetched_cnt += 1

                    old = [] if full_refresh else cache['series'].get(m['id'], {}).get('points', [])
                    merged = merge_points(old, pts)
                    if merged:
                        cache['series'][m['id']] = {
                            'source': m['source_label'],
                            'code': m['wind_code'],
                            'points': merged,
                            'status': 'ok',
                            'last_fetched': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        }
                        ok_cnt += 1
                    else:
                        empty_list.append((m['id'], m['wind_code'], m['name'], ws.Cells(1, col).Value, ws.Cells(1, col + 1).Value))
            finally:
                try:
                    wb.Close(False)
                except Exception:
                    pass

            print(f'  Batch {b_idx // batch_size + 1}/{(len(metrics) + batch_size - 1) // batch_size} 完成 (累计有效: {ok_cnt}, 本次实拉: {live_fetched_cnt})')
            # Save cache incrementally after each batch for resumability!
            save_raw_cache(cache)
    finally:
        try:
            excel.Quit()
        except Exception:
            pass

    print(f'[Wind Excel Plugin] 拉取完成: 缓存有效={ok_cnt}/{len(metrics)}, 本次实拉={live_fetched_cnt}/{len(metrics)}, 未出数={len(empty_list)}')
    for item in empty_list:
        print('  [EMPTY]', item)

    min_live = max(1, int(len(metrics) * 0.5))
    if live_fetched_cnt < min_live:
        raise RuntimeError(
            f'本次从 Wind 实际拉取到数据的指标仅 {live_fetched_cnt}/{len(metrics)}（低于阈值 {min_live}），'
            '请检查 Wind 终端是否已登录、网络是否连通或 Wind 额度状态。'
        )
    return {'ok_cnt': ok_cnt, 'live_fetched_cnt': live_fetched_cnt, 'total': len(metrics)}


def main():
    parser = argparse.ArgumentParser(description='Fetch all 91 SW3 prosperity indicators via Wind Excel plugin')
    parser.add_argument('--end-date', default=datetime.date.today().isoformat())
    parser.add_argument('--full', action='store_true', help='忽略本地缓存从 history_start 全量重拉')
    parser.add_argument('--silent', action='store_true', help='静默隐藏 Excel 窗口拉取（适合后台自动任务）')
    args = parser.parse_args()

    catalog = load_catalog()
    cache = load_raw_cache()
    fetch_via_wind_excel(catalog, cache, args.end_date, full_refresh=args.full, silent=args.silent)
    save_raw_cache(cache)
    print(f'原始缓存已保存: {RAW_CACHE_PATH}')


if __name__ == '__main__':
    main()
