#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - 周日一键更新与发布编排脚本（Wind Excel 插件版）
前提：保持 Wind 终端处于已登录状态。
用法：
  python update_weekly.py                  # 增量拉取本周 Wind 数据 + 聚合校验 + 更新本地快照
  python update_weekly.py --push           # 更新完成后自动免密 git commit & push 发布到 GitHub Pages
  python update_weekly.py --full           # 忽略缓存从 2026-01-01 全量重拉
"""
import argparse
import datetime
import os
import shutil
import subprocess
import sys

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))


def find_git():
    g = shutil.which('git')
    if g:
        return g
    cand = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Git', 'cmd', 'git.exe')
    if os.path.exists(cand):
        return cand
    raise FileNotFoundError('未找到 git.exe，请检查 Git 安装。')


def run_step(cmd, desc):
    print(f"\n>>> {desc}")
    res = subprocess.run(cmd, cwd=PROJECT_ROOT)
    if res.returncode != 0:
        raise RuntimeError(f"步骤失败 ({desc}), 退出码 {res.returncode}")


def main():
    parser = argparse.ArgumentParser(description='周日一键更新申万三级行业周度景气看板（Wind 版）')
    parser.add_argument('--end-date', default=datetime.date.today().isoformat())
    parser.add_argument('--full', action='store_true', help='从起始日期全量重拉')
    parser.add_argument('--push', action='store_true', help='校验通过后自动 git commit & push 发布到 GitHub Pages')
    args = parser.parse_args()

    py = sys.executable
    fetch_cmd = [py, 'fetch_data.py', '--end-date', args.end_date]
    if args.full:
        fetch_cmd.append('--full')
    run_step(fetch_cmd, '1/3 通过已登录的 Wind Excel 插件增量拉取全部 91 项指标')
    run_step([py, 'compute_metrics.py'], '2/3 周度聚合、质量校验并生成公开快照')

    if args.push:
        print('\n>>> 3/3 自动免密推送更新至 GitHub Pages')
        git = find_git()
        status = subprocess.check_output([git, 'status', '--porcelain', 'public/api/weekly.json'], cwd=PROJECT_ROOT, text=True).strip()
        if not status:
            print('公开快照无实质变化（no-op），无需提交推送。')
        else:
            run_step([git, 'add', 'public/api/weekly.json', 'config/metrics_catalog.json'], '暂存最新快照')
            msg = f"data: weekly Wind prosperity update through {args.end_date}"
            run_step([git, 'commit', '-m', msg], '提交周度更新')
            run_step([git, 'push'], '推送至远端 GitHub 仓库（SSH Deploy Key 免密）')
            print('推送成功！GitHub Pages 将在 1 分钟内自动刷新线上网页。')
    else:
        print('\n>>> 3/3 本地更新已完成（如需推送线上，请加 --push 或直接双击 周日一键更新.bat）')


if __name__ == '__main__':
    main()
