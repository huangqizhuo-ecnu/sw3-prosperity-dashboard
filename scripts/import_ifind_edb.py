#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
自动解析 Astra/人工从 iFinD EDB 导出的 Excel (config/ifind_edb_export.xlsx)，
提取每一列的 iFinD EDB 指标 ID 与中文名称，与 config/edb_mapping.csv 中的 37 个指标匹配并回填。
"""
import csv
import os
import re
import openpyxl

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDB_CSV = os.path.join(PROJECT_ROOT, 'config', 'edb_mapping.csv')
EXPORT_XLSX = os.path.join(PROJECT_ROOT, 'config', 'ifind_edb_export.xlsx')

ID_PATTERN = re.compile(r'\b([A-Z]\d{6,10})\b')


def extract_ids_from_excel(xlsx_path):
    """Scan top 10 rows of all sheets for iFinD EDB IDs and indicator names."""
    wb = openpyxl.load_workbook(xlsx_path, data_only=False)
    found = []  # list of (edb_id, indicator_name, sheet_name, col_idx)
    seen = set()
    for sname in wb.sheetnames:
        ws = wb[sname]
        max_c = min(ws.max_column, 200)
        for c in range(1, max_c + 1):
            col_texts = []
            edb_id = None
            for r in range(1, min(ws.max_row, 12) + 1):
                v = ws.cell(r, c).value
                if v is None:
                    continue
                s = str(v).strip()
                col_texts.append(s)
                m = ID_PATTERN.search(s)
                if m and not edb_id:
                    edb_id = m.group(1)
            if edb_id and edb_id not in seen:
                seen.add(edb_id)
                # Pick the longest Chinese descriptive header as indicator name
                cn_candidates = [t for t in col_texts if any('\u4e00' <= ch <= '\u9fff' for ch in t) and not t.startswith('=')]
                name = max(cn_candidates, key=len) if cn_candidates else ''
                found.append((edb_id, name, sname, c))
    wb.close()
    return found


def score_match(target_name, target_desc, cand_name):
    if not cand_name:
        return 0
    t_tokens = set(re.findall(r'[\u4e00-\u9fff]{2,}|[A-Za-z0-9]+', target_name + ' ' + target_desc))
    c_tokens = set(re.findall(r'[\u4e00-\u9fff]{2,}|[A-Za-z0-9]+', cand_name))
    # Character bigram overlap
    def bigrams(s):
        clean = re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', s.lower())
        return {clean[i:i+2] for i in range(max(0, len(clean)-1))}
    bg1, bg2 = bigrams(target_name), bigrams(cand_name)
    inter = len(bg1 & bg2)
    tok_inter = len(t_tokens & c_tokens)
    return inter * 2 + tok_inter * 3


def main():
    if not os.path.exists(EXPORT_XLSX):
        print(f"[ERROR] 未找到导出文件: {EXPORT_XLSX}")
        return
    exported = extract_ids_from_excel(EXPORT_XLSX)
    print(f"从 {os.path.basename(EXPORT_XLSX)} 中解析出 {len(exported)} 个唯一 iFinD EDB ID：")
    for eid, nm, sn, ci in exported:
        print(f"  {eid:12s} | {nm}")

    with open(EDB_CSV, 'r', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))

    matched = 0
    for row in rows:
        if row.get('ifind_edb_id', '').strip():
            matched += 1
            continue
        best_s, best_eid, best_nm = 0, '', ''
        for eid, nm, _, _ in exported:
            sc = score_match(row['name'], row['orig_desc'], nm)
            if sc > best_s:
                best_s, best_eid, best_nm = sc, eid, nm
        if best_s >= 6:
            row['ifind_edb_id'] = best_eid
            matched += 1
            print(f"  [MATCH score={best_s:2d}] {row['name']} -> {best_eid} ({best_nm})")
        else:
            print(f"  [UNMATCHED] {row['name']} (best={best_eid} {best_nm} score={best_s})")

    with open(EDB_CSV, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n完成！已回填 {matched}/{len(rows)} 个 EDB ID 到 {EDB_CSV}")


if __name__ == '__main__':
    main()
