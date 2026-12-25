#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - 周度聚合、质量校验与静态 JSON 快照生成模块
"""
import datetime
import json
import os
import shutil
from collections import defaultdict

from fetch_data import load_catalog_with_edb, load_raw_cache

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC_JSON = os.path.join(PROJECT_ROOT, 'public', 'api', 'weekly.json')
BACKUP_DIR = os.path.join(PROJECT_ROOT, 'data', 'backups')


def aggregate_to_weekly(points, rule):
    """
    将原始 [YYYY-MM-DD, value] 序列按规则聚合成周度序列：
      - 日转周末 / 原生周度 / 当周日均 : 取该 ISO 周内最后一个有效值
      - 日转周均                       : 取该 ISO 周内所有有效交易日均值
      - 日转周合计                     : 取该 ISO 周内所有有效交易日之和
    返回按周观察日期（该周最后一个有效日期）升序排列的记录列表。
    """
    if not points:
        return []
    by_week = defaultdict(list)
    for d_str, v in points:
        if v is None:
            continue
        dt = datetime.date.fromisoformat(d_str)
        iso_y, iso_w, _ = dt.isocalendar()
        by_week[(iso_y, iso_w)].append((d_str, float(v)))

    weekly = []
    for (iy, iw) in sorted(by_week.keys()):
        items = sorted(by_week[(iy, iw)], key=lambda x: x[0])
        obs_date = items[-1][0]
        vals = [x[1] for x in items]
        if rule == '日转周均':
            w_val = sum(vals) / len(vals)
        elif rule == '日转周合计':
            w_val = sum(vals)
        else:
            w_val = vals[-1]
        weekly.append({
            'week_key': f'{iy}-W{iw:02d}',
            'date': obs_date,
            'value': round(w_val, 4),
            'n_obs': len(vals),
        })

    # Compute WoW diff/pct and YTD pct
    base_val = weekly[0]['value'] if weekly else None
    for i, rec in enumerate(weekly):
        if i == 0:
            rec['wow_diff'] = None
            rec['wow_pct'] = None
        else:
            prev = weekly[i - 1]['value']
            diff = rec['value'] - prev
            rec['wow_diff'] = round(diff, 4)
            rec['wow_pct'] = round(diff / abs(prev) * 100.0, 2) if prev != 0 else None
        if base_val and base_val != 0:
            rec['ytd_pct'] = round((rec['value'] / base_val - 1.0) * 100.0, 2)
        else:
            rec['ytd_pct'] = None
    return weekly


def validate_snapshot(snapshot):
    """Data quality checks before publishing."""
    today = datetime.date.today().isoformat()
    errors = []
    ready_count = 0
    for s in snapshot['series']:
        pts = s['weekly']
        if s['status'] == 'ok':
            ready_count += 1
            if not pts:
                errors.append(f"{s['id']} marked ok but has 0 weekly points")
                continue
            dates = [p['date'] for p in pts]
            if dates != sorted(set(dates)):
                errors.append(f"{s['id']} dates not strictly increasing")
            if dates[-1] > today:
                errors.append(f"{s['id']} contains future date {dates[-1]}")
    if ready_count == 0:
        errors.append("No ready series with valid data; refusing to publish empty snapshot")
    return errors


def build_and_publish():
    catalog = load_catalog_with_edb()
    cache = load_raw_cache()

    series_out = []
    all_week_keys = set()
    latest_dates = []
    up_cnt, down_cnt, flat_cnt = 0, 0, 0

    for m in catalog['metrics']:
        raw_entry = cache['series'].get(m['id'])
        pts = raw_entry.get('points', []) if raw_entry else []
        weekly = aggregate_to_weekly(pts, m['weekly_rule'])
        if weekly:
            status = 'ok'
            as_of = weekly[-1]['date']
            latest_dates.append(as_of)
            for w in weekly:
                all_week_keys.add(w['week_key'])
            last_pct = weekly[-1].get('wow_pct')
            if last_pct is not None:
                if last_pct > 0:
                    up_cnt += 1
                elif last_pct < 0:
                    down_cnt += 1
                else:
                    flat_cnt += 1
        else:
            status = 'pending_edb' if m['source_type'] == 'ifind_edb' and not m.get('ifind_edb_id') else 'missing'
            as_of = None

        series_out.append({
            'id': m['id'],
            'name': m['name'],
            'wind_code': m['wind_code'],
            'source_code': m.get('ifind_code') or m.get('ifind_edb_id') or m.get('sina_symbol') or '',
            'source_label': m['source_label'],
            'weekly_rule': m['weekly_rule'],
            'unit': m['unit'],
            'orig_desc': m['orig_desc'],
            'status': status,
            'as_of': as_of,
            'latest_value': weekly[-1]['value'] if weekly else None,
            'latest_wow_diff': weekly[-1]['wow_diff'] if weekly else None,
            'latest_wow_pct': weekly[-1]['wow_pct'] if weekly else None,
            'latest_ytd_pct': weekly[-1]['ytd_pct'] if weekly else None,
            'weekly': weekly,
        })

    # Build SW1 -> SW2 -> SW3 hierarchy index for frontend cascading filters
    sw_tree = {}
    for mp in catalog['mappings']:
        sw_tree.setdefault(mp['sw1'], {}).setdefault(mp['sw2'], set()).add(mp['sw3'])
    hierarchy = {
        sw1: {sw2: sorted(list(sw3s)) for sw2, sw3s in sw2_map.items()}
        for sw1, sw2_map in sorted(sw_tree.items())
    }

    now_bj = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    through_date = max(latest_dates) if latest_dates else None
    ready_n = sum(1 for s in series_out if s['status'] == 'ok')
    pending_n = sum(1 for s in series_out if s['status'] == 'pending_edb')

    snapshot = {
        'meta': {
            'schema_version': 1,
            'timezone': 'Asia/Shanghai',
            'published_at': now_bj,
            'through': through_date,
            'history_start': catalog.get('history_start', '2026-01-01'),
            'total_indicators': len(series_out),
            'ready_indicators': ready_n,
            'pending_edb_indicators': pending_n,
            'week_count': len(all_week_keys),
            'latest_week_up': up_cnt,
            'latest_week_down': down_cnt,
            'latest_week_flat': flat_cnt,
            'source': '同花顺 iFinD（国内期货/南华指数/全A成交/EDB）+ 新浪外盘期货（LME/COMEX/ICE）',
        },
        'hierarchy': hierarchy,
        'mappings': catalog['mappings'],
        'series': series_out,
    }

    errors = validate_snapshot(snapshot)
    if errors:
        print("VALIDATION FAILED! Keeping previous snapshot intact:")
        for e in errors:
            print("  -", e)
        raise SystemExit(1)

    # Backup previous snapshot if exists
    os.makedirs(BACKUP_DIR, exist_ok=True)
    if os.path.exists(PUBLIC_JSON):
        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        shutil.copy2(PUBLIC_JSON, os.path.join(BACKUP_DIR, f'weekly_{ts}.json'))

    os.makedirs(os.path.dirname(PUBLIC_JSON), exist_ok=True)
    tmp_path = PUBLIC_JSON + '.tmp'
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(snapshot, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp_path, PUBLIC_JSON)

    print(f"Published {PUBLIC_JSON} | through={through_date} | ready={ready_n}/{len(series_out)} | weeks={len(all_week_keys)} | up={up_cnt}, down={down_cnt}")


if __name__ == '__main__':
    build_and_publish()
