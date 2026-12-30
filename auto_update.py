#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
申万三级行业周度景气指标 - 开机联网自动静默更新与 GitHub 自动推送程序

设计原则：
1. 无需周日手动操作：配合 Windows 计划任务（开机登录 + 每小时轮询），只要开机联网且 Wind 终端已运行，
   自动判断最新完整自然周（截至最近一个已结束周日）是否尚未发布；若未发布则自动拉取并推送至 GitHub Pages。
2. 零重复消耗额度：若目标周已完成发布与推送，毫秒级退出，不启动 Excel、不调用 Wind。
3. 零弹窗打扰：配合 pythonw.exe 与 CREATE_NO_WINDOW + Excel 后台静默模式（--silent），全程无黑框、不抢焦点。
4. 防不完整周失真：
   - 周一~周六开机：目标周日为刚过去的周日（周日全天数据已落盘）；
   - 周日 >= 20:00 开机：目标周日为今天（本周日）；
   - 周日 < 20:00 开机：若上周日漏跑先补上周日，本周日等今晚 20:00 后或周一开机自动封账。
5. 防未登录误判 & 断点补推：
   - 先检测网络连通性（开机 Wi-Fi 慢半拍时最多等待 90 秒）与 Wind 进程（WMain.exe）；
   - 若上次 commit 成功但 push 因断网失败，下次联网优先补推；
   - fetch_data.py 会校验实拉指标数 >= 50%，Wind 未登录时安全失败、保留线上旧快照，等待后续轮询自动重试。
"""
import argparse
import datetime
import json
import logging
from logging.handlers import RotatingFileHandler
import msvcrt
import os
import shutil
import socket
import subprocess
import sys
import time

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, 'data')
LOG_DIR = os.path.join(DATA_DIR, 'logs')
LOG_PATH = os.path.join(LOG_DIR, 'auto_update.log')
STATE_PATH = os.path.join(DATA_DIR, 'auto_update_state.json')
LOCK_PATH = os.path.join(DATA_DIR, 'auto_update.lock')
PUBLIC_JSON = os.path.join(PROJECT_ROOT, 'public', 'api', 'weekly.json')

CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0x08000000)


def setup_logger(console=False):
    os.makedirs(LOG_DIR, exist_ok=True)
    logger = logging.getLogger('sw3_auto_update')
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
    fh = RotatingFileHandler(LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=3, encoding='utf-8')
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    if console and sys.stdout is not None:
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        logger.addHandler(sh)
    return logger


def get_target_sunday(now=None, sunday_ready_hour=20):
    """计算当前时刻应该完成发布的最新完整周日（YYYY-MM-DD）。"""
    dt = now or datetime.datetime.now()
    today = dt.date()
    wd = today.weekday()  # Mon=0 ... Sun=6
    if wd == 6:
        if dt.hour >= sunday_ready_hour:
            return today.isoformat()
        return (today - datetime.timedelta(days=7)).isoformat()
    last_sunday = today - datetime.timedelta(days=wd + 1)
    return last_sunday.isoformat()


def load_state():
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    # 首次运行时尝试从现有快照推断已完成周日
    inferred = None
    if os.path.exists(PUBLIC_JSON):
        try:
            snap = json.load(open(PUBLIC_JSON, 'r', encoding='utf-8'))
            meta = snap.get('meta', {})
            inferred = meta.get('cutoff_date') or meta.get('through')
        except Exception:
            pass
    return {
        'last_completed_sunday': inferred,
        'last_run_at': None,
        'last_status': 'initialized',
        'last_message': f'从现有快照初始化 (cutoff={inferred})' if inferred else '尚未执行自动更新',
        'consecutive_failures': 0,
        'last_failure_date': None,
        'daily_failure_count': 0,
    }


def save_state(state):
    os.makedirs(DATA_DIR, exist_ok=True)
    state['last_run_at'] = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    tmp = STATE_PATH + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_PATH)


def acquire_lock():
    os.makedirs(DATA_DIR, exist_ok=True)
    fp = open(LOCK_PATH, 'a+')
    try:
        fp.seek(0)
        msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
        fp.seek(0)
        fp.truncate()
        fp.write(f'{os.getpid()} {datetime.datetime.now().isoformat()}\n')
        fp.flush()
        return fp
    except OSError:
        fp.close()
        return None


def release_lock(fp):
    if fp is None:
        return
    try:
        fp.seek(0)
        msvcrt.locking(fp.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    try:
        fp.close()
    except OSError:
        pass


def find_git():
    g = shutil.which('git')
    if g:
        return g
    cand = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Programs', 'Git', 'cmd', 'git.exe')
    if os.path.exists(cand):
        return cand
    raise FileNotFoundError('未找到 git.exe')


def find_python():
    """子进程优先使用与当前解释器同目录的 python.exe，配合 CREATE_NO_WINDOW 静默运行并完整捕获 stdout/stderr。"""
    exe_dir = os.path.dirname(sys.executable)
    cand = os.path.join(exe_dir, 'python.exe')
    if os.path.exists(cand):
        return cand
    return sys.executable


def run_hidden(cmd, cwd=PROJECT_ROOT, timeout=300):
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )


def check_network_once(timeout=5):
    for host, port in (('github.com', 22), ('github.com', 443), ('223.5.5.5', 53)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def wait_for_network(max_wait_sec=90, interval_sec=15, logger=None):
    deadline = time.time() + max_wait_sec
    attempt = 0
    while True:
        attempt += 1
        if check_network_once():
            return True
        if time.time() >= deadline:
            return False
        if logger:
            logger.info(f'网络尚未就绪（第 {attempt} 次检测），{interval_sec} 秒后重试...')
        time.sleep(interval_sec)


def is_wind_running():
    try:
        res = run_hidden(['tasklist', '/FI', 'IMAGENAME eq WMain.exe', '/NH'], timeout=15)
        return 'wmain.exe' in (res.stdout or '').lower()
    except Exception:
        return False


def has_unpushed_commits(git):
    try:
        res = run_hidden([git, 'rev-list', '--count', 'origin/main..HEAD'], timeout=20)
        if res.returncode == 0:
            return int((res.stdout or '0').strip() or '0')
    except Exception:
        pass
    return 0


def push_with_retry(git, logger, retries=3, delay=15):
    last_err = ''
    for i in range(1, retries + 1):
        res = run_hidden([git, 'push', 'origin', 'main'], timeout=90)
        if res.returncode == 0:
            return True, (res.stdout + '\n' + res.stderr).strip()
        last_err = (res.stdout + '\n' + res.stderr).strip()
        logger.warning(f'git push 第 {i}/{retries} 次失败: {last_err}')
        if i < retries:
            time.sleep(delay)
    return False, last_err


def git_commit_and_push_snapshot(git, target_sunday, logger):
    status_res = run_hidden(
        [git, 'status', '--porcelain', 'public/api/weekly.json', 'config/metrics_catalog.json'],
        timeout=30,
    )
    changed = (status_res.stdout or '').strip()
    if changed:
        through = target_sunday
        if os.path.exists(PUBLIC_JSON):
            try:
                snap = json.load(open(PUBLIC_JSON, 'r', encoding='utf-8'))
                through = snap.get('meta', {}).get('through') or target_sunday
            except Exception:
                pass
        add_res = run_hidden([git, 'add', 'public/api/weekly.json', 'config/metrics_catalog.json'], timeout=30)
        if add_res.returncode != 0:
            raise RuntimeError(f'git add 失败: {add_res.stderr}')
        msg = f'data: weekly Wind prosperity update through {through}'
        commit_res = run_hidden(
            [git, 'commit', '--only', 'public/api/weekly.json', 'config/metrics_catalog.json', '-m', msg],
            timeout=30,
        )
        if commit_res.returncode != 0:
            # 兜底：若 --only 无实质改动则跳过
            combined = (commit_res.stdout + '\n' + commit_res.stderr).strip()
            if 'nothing to commit' not in combined.lower():
                raise RuntimeError(f'git commit 失败: {combined}')
        else:
            logger.info(f'已提交快照变更: {msg}')
    else:
        logger.info('public/api/weekly.json 与上次提交无实质差异。')

    unpushed = has_unpushed_commits(git)
    if unpushed > 0:
        logger.info(f'检测到 {unpushed} 个待推送提交，开始免密推送至 GitHub...')
        ok, detail = push_with_retry(git, logger)
        if not ok:
            raise RuntimeError(f'git push 多次重试仍失败: {detail}')
        logger.info('推送 GitHub 成功！GitHub Pages 将在 1 分钟内自动更新。')
        return True
    return False


def print_status(sunday_ready_hour=20):
    state = load_state()
    target = get_target_sunday(sunday_ready_hour=sunday_ready_hour)
    net_ok = check_network_once(timeout=3)
    wind_ok = is_wind_running()
    git = find_git()
    unpushed = has_unpushed_commits(git)

    print('=' * 64)
    print('  申万三级行业周度景气看板 - 自动更新状态')
    print('=' * 64)
    print(f'当前时间           : {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print(f'目标完整周日       : {target}')
    print(f'已完成最新周日     : {state.get("last_completed_sunday") or "无"}')
    need_run = (state.get('last_completed_sunday') or '') < target or unpushed > 0
    print(f'当前是否需要更新   : {"是" if need_run else "否（已同步最新完整周）"}')
    print(f'网络连通 (GitHub)  : {"正常" if net_ok else "未连通"}')
    print(f'Wind 终端进程      : {"运行中 (WMain.exe)" if wind_ok else "未启动"}')
    print(f'本地待推送提交数   : {unpushed}')
    print(f'上次检查时间       : {state.get("last_run_at") or "无"}')
    print(f'上次状态           : {state.get("last_status")} | {state.get("last_message")}')
    print(f'连续失败次数       : {state.get("consecutive_failures", 0)} (今日: {state.get("daily_failure_count", 0)})')
    print(f'日志文件           : {LOG_PATH}')
    print('-' * 64)
    if os.path.exists(LOG_PATH):
        with open(LOG_PATH, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()[-15:]
        print('最近 15 条运行日志:')
        for ln in lines:
            print('  ' + ln.rstrip())
    else:
        print('暂无运行日志。')


def main():
    parser = argparse.ArgumentParser(description='开机联网自动更新申万三级行业景气看板并推送 GitHub')
    parser.add_argument('--force', action='store_true', help='忽略已完成周记录，强制立即执行一轮更新与推送')
    parser.add_argument('--dry-run', action='store_true', help='仅检查条件与目标周日，不实际拉数与推送')
    parser.add_argument('--status', action='store_true', help='查看当前自动更新状态与最近日志')
    parser.add_argument('--console', action='store_true', help='同时向控制台输出日志')
    parser.add_argument('--sunday-hour', type=int, default=20, help='周日当天满几时后开始封账本周日（默认 20）')
    parser.add_argument('--wait-net', type=int, default=90, help='开机后等待网络就绪最长秒数（默认 90）')
    args = parser.parse_args()

    if args.status:
        print_status(sunday_ready_hour=args.sunday_hour)
        return 0

    logger = setup_logger(console=args.console)
    lock_fp = acquire_lock()
    if lock_fp is None:
        logger.info('检测到已有自动更新实例正在运行，本次跳过。')
        return 0

    try:
        state = load_state()
        target_sunday = get_target_sunday(sunday_ready_hour=args.sunday_hour)
        last_done = state.get('last_completed_sunday') or ''
        today_str = datetime.date.today().isoformat()
        git = find_git()
        unpushed = has_unpushed_commits(git)

        # 1. 快速幂等判断：目标周日已完成且无待推送提交 -> 毫秒级退出（0 消耗）
        if not args.force and last_done >= target_sunday and unpushed == 0:
            msg = f'目标周日 {target_sunday} 已于此前完成发布与推送，本次跳过。'
            logger.info(msg)
            state['last_status'] = 'noop_already_done'
            state['last_message'] = msg
            save_state(state)
            return 0

        # 2. 当日失败次数保护（防止 Wind 打开但未登录时每小时重复弹后台 Excel）
        if not args.force and state.get('last_failure_date') == today_str and state.get('daily_failure_count', 0) >= 4:
            msg = f'今日已连续失败 {state.get("daily_failure_count")} 次（疑似 Wind 未登录或额度异常），今日暂停自动重试；请登录后手动双击一键更新或次日自动恢复。'
            logger.warning(msg)
            return 0

        if args.dry_run:
            net_ok = check_network_once(timeout=3)
            wind_ok = is_wind_running()
            logger.info(
                f'[DRY-RUN] target_sunday={target_sunday}, last_done={last_done or "none"}, '
                f'unpushed={unpushed}, net_ok={net_ok}, wind_running={wind_ok}'
            )
            return 0

        # 3. 检查联网（开机场景自动等待最多 90 秒）
        if not wait_for_network(max_wait_sec=args.wait_net, interval_sec=15, logger=logger):
            msg = f'等待 {args.wait_net}s 后仍未检测到网络连接，待下次定时检查自动重试。'
            logger.info(msg)
            state['last_status'] = 'waiting_network'
            state['last_message'] = msg
            save_state(state)
            return 0

        # 4. 如果目标周已完成，仅剩上次断网未推送的提交 -> 直接补推，不消耗 Wind 额度
        if not args.force and last_done >= target_sunday and unpushed > 0:
            logger.info(f'目标周日 {target_sunday} 本地已生成，仅补推 {unpushed} 个未推送提交...')
            ok, detail = push_with_retry(git, logger)
            if not ok:
                raise RuntimeError(f'补推失败: {detail}')
            state['last_status'] = 'success'
            state['last_message'] = f'已补推目标周日 {target_sunday} 更新至 GitHub'
            state['consecutive_failures'] = 0
            state['daily_failure_count'] = 0
            save_state(state)
            return 0

        # 5. 检查 Wind 终端是否运行
        if not is_wind_running():
            msg = f'需要更新至 {target_sunday}，但未检测到 Wind 终端进程 (WMain.exe)，待 Wind 启动后下次检查自动执行。'
            logger.info(msg)
            state['last_status'] = 'waiting_wind'
            state['last_message'] = msg
            save_state(state)
            return 0

        # 6. 执行静默增量拉取与截断至 target_sunday 的周度计算
        py = find_python()
        logger.info(f'开始自动更新完整周数据 (target_sunday={target_sunday})...')

        fetch_res = run_hidden(
            [py, 'fetch_data.py', '--end-date', target_sunday, '--silent'],
            timeout=600,
        )
        if fetch_res.stdout:
            for line in fetch_res.stdout.strip().splitlines()[-8:]:
                logger.info('  [fetch] ' + line)
        if fetch_res.returncode != 0:
            err = (fetch_res.stderr or fetch_res.stdout or '').strip()
            raise RuntimeError(f'Wind 拉取失败 (code={fetch_res.returncode}): {err[-500:]}')

        comp_res = run_hidden(
            [py, 'compute_metrics.py', '--cutoff-date', target_sunday],
            timeout=120,
        )
        if comp_res.stdout:
            for line in comp_res.stdout.strip().splitlines()[-5:]:
                logger.info('  [compute] ' + line)
        if comp_res.returncode != 0:
            err = (comp_res.stderr or comp_res.stdout or '').strip()
            raise RuntimeError(f'周度聚合校验失败 (code={comp_res.returncode}): {err[-500:]}')

        # 7. 提交并推送至 GitHub Pages
        pushed = git_commit_and_push_snapshot(git, target_sunday, logger)

        state['last_completed_sunday'] = target_sunday
        state['last_status'] = 'success'
        state['last_message'] = (
            f'已自动更新至完整周日 {target_sunday} 并推送至 GitHub Pages'
            if pushed else f'已核验截至 {target_sunday}，快照无变化'
        )
        state['consecutive_failures'] = 0
        state['daily_failure_count'] = 0
        save_state(state)
        logger.info('自动更新全流程完成: ' + state['last_message'])
        return 0

    except Exception as exc:
        err_msg = str(exc)
        logger.error(f'自动更新异常: {err_msg}')
        state = load_state()
        today_str = datetime.date.today().isoformat()
        state['last_status'] = 'failed'
        state['last_message'] = err_msg[:300]
        state['consecutive_failures'] = state.get('consecutive_failures', 0) + 1
        if state.get('last_failure_date') == today_str:
            state['daily_failure_count'] = state.get('daily_failure_count', 0) + 1
        else:
            state['last_failure_date'] = today_str
            state['daily_failure_count'] = 1
        save_state(state)
        return 1
    finally:
        release_lock(lock_fp)


if __name__ == '__main__':
    sys.exit(main())
