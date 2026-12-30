#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - 周度一键更新与发布编排脚本（Wind Excel 插件版）
前提：保持 Wind 终端处于已登录状态。
用法：
  python update_weekly.py                  # 增量拉取 Wind 数据 + 截断至最近完整周日 + 校验并更新本地快照
  python update_weekly.py --push           # 更新完成后自动免密 git commit & push 发布到 GitHub Pages
  python update_weekly.py --cutoff-date 2026-12-27 --push  # 指定截断日期发布
  python update_weekly.py --full           # 忽略缓存从 history_start 全量重拉
"""
import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys

from compute_metrics import get_default_cutoff_date

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
PUBLIC_JSON = os.path.join(PROJECT_ROOT, 'public', 'api', 'weekly.json')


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
    parser = argparse.ArgumentParser(description='一键更新申万三级行业周度景气看板（Wind 版）')
    parser.add_argument('--end-date', default=None, help='Wind 拉取截止日期（默认与截断日期一致；指定 --include-partial-week 时默认今天）')
    parser.add_argument('--cutoff-date', default=None, help='周度快照截断日期（默认最近一个完整周日，防止周中不完整周合计失真）')
    parser.add_argument('--include-partial-week', action='store_true', help='允许发布当前未结束自然周')
    parser.add_argument('--full', action='store_true', help='从起始日期全量重拉')
    parser.add_argument('--silent', action='store_true', help='后台静默隐藏 Excel 窗口拉取')
    parser.add_argument('--skip-fetch', action='store_true', help='跳过 Wind 拉取，直接用本地缓存重算并发布')
    parser.add_argument('--push', action='store_true', help='校验通过后自动 git commit & push 发布到 GitHub Pages')
    args = parser.parse_args()

    effective_cutoff = None if args.include_partial_week else (args.cutoff_date or get_default_cutoff_date())
    fetch_end = args.end_date or effective_cutoff or datetime.date.today().isoformat()

    py = sys.executable
    if not args.skip_fetch:
        fetch_cmd = [py, 'fetch_data.py', '--end-date', fetch_end]
        if args.full:
            fetch_cmd.append('--full')
        if args.silent:
            fetch_cmd.append('--silent')
        run_step(fetch_cmd, f'1/3 通过已登录的 Wind Excel 插件增量拉取全部 91 项指标 (截至 {fetch_end})')
    else:
        print('\n>>> 1/3 跳过 Wind 拉取，复用本地最新缓存')

    compute_cmd = [py, 'compute_metrics.py']
    if args.include_partial_week:
        compute_cmd.append('--include-partial-week')
    elif effective_cutoff:
        compute_cmd.extend(['--cutoff-date', effective_cutoff])
    run_step(compute_cmd, f'2/3 周度聚合、质量校验并生成公开快照 (cutoff={effective_cutoff or "none"})')

    if args.push:
        print('\n>>> 3/3 自动免密推送更新至 GitHub Pages')
        git = find_git()
        status = subprocess.check_output(
            [git, 'status', '--porcelain', 'public/api/weekly.json', 'config/metrics_catalog.json'],
            cwd=PROJECT_ROOT, text=True
        ).strip()
        if not status:
            print('公开快照无实质变化（no-op），无需提交推送。')
        else:
            through = effective_cutoff or fetch_end
            if os.path.exists(PUBLIC_JSON):
                try:
                    snap = json.load(open(PUBLIC_JSON, encoding='utf-8'))
                    through = snap.get('meta', {}).get('through') or through
                except Exception:
                    pass
            run_step([git, 'add', 'public/api/weekly.json', 'config/metrics_catalog.json'], '暂存最新快照')
            msg = f"data: weekly Wind prosperity update through {through}"
            run_step([git, 'commit', '-m', msg], '提交周度更新')
            run_step([git, 'push'], '推送至远端 GitHub 仓库（SSH Deploy Key 免密）')
            print('推送成功！GitHub Pages 将在 1 分钟内自动刷新线上网页。')
    else:
        print('\n>>> 3/3 本地更新已完成（如需推送线上，请加 --push 或直接双击 周日一键更新.bat）')


if __name__ == '__main__':
    main()
