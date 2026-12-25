#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - 周日一键更新与发布编排脚本
用法：
  python update_weekly.py                  # 默认交互登录 iFinD 拉数 + 聚合校验 + 更新本地网页 JSON
  python update_weekly.py --push           # 更新完成后自动 git commit & push 到 GitHub Pages
  python update_weekly.py --mode excel     # 复用本机已登录的 iFinD 终端 + Excel 插件免密更新
"""
import argparse
import datetime
import os
import subprocess
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def run_step(cmd, desc):
    print(f"\n>>> {desc}")
    res = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if res.returncode != 0:
        raise RuntimeError(f"步骤失败 ({desc}), 退出码 {res.returncode}")


def main():
    parser = argparse.ArgumentParser(description='周日一键更新申万三级行业周度景气看板')
    parser.add_argument('--mode', choices=['ifindpy', 'excel', 'sina-only'], default='ifindpy')
    parser.add_argument('--end-date', default=datetime.date.today().isoformat())
    parser.add_argument('--push', action='store_true', help='校验通过后自动 git commit & push 发布到 GitHub Pages')
    args = parser.parse_args()

    py = sys.executable
    run_step([py, 'fetch_data.py', '--mode', args.mode, '--end-date', args.end_date], '1/3 增量拉取本周指标数据')
    run_step([py, 'compute_metrics.py'], '2/3 周度聚合、质量校验并生成公开快照')

    if args.push:
        print('\n>>> 3/3 推送更新至 GitHub Pages')
        status = subprocess.check_output(['git', 'status', '--porcelain', 'public/api/weekly.json'], cwd=PROJECT_ROOT, text=True).strip()
        if not status:
            print('公开快照无实质变化（no-op），无需提交推送。')
        else:
            run_step(['git', 'add', 'public/api/weekly.json', 'config/edb_mapping.csv', 'config/metrics_catalog.json'], '暂存最新快照')
            msg = f"data: weekly prosperity update through {args.end_date}"
            run_step(['git', 'commit', '-m', msg], '提交周度更新')
            run_step(['git', 'push'], '推送至远端 GitHub 仓库')
            print('推送成功！GitHub Pages 将在 1-2 分钟内自动刷新线上网页。')
    else:
        print('\n>>> 3/3 本地更新已完成（如需推送线上，请加 --push 参数或运行周日一键更新脚本）')


if __name__ == '__main__':
    main()
