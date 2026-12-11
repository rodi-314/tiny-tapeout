#!/usr/bin/env python3
"""Expose concise, non-secret hardening diagnostics in GitHub check annotations."""
import json
from pathlib import Path
import re


def annotate(title, message):
    message = re.sub(r'\x1b\[[0-9;]*m', '', message)
    message = message[-10000:].replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
    print(f'::error title={title}::{message}', flush=True)


def main():
    for name in ('src/user_config.json', 'src/config_merged.json'):
        p = Path(name)
        if p.exists():
            try:
                config = json.loads(p.read_text())
                subset = {key: config.get(key) for key in ('SYNTH_LATCH_MAP', 'CLOCK_PERIOD', 'PL_TARGET_DENSITY_PCT', 'SYNTH_STRATEGY')}
                annotate(name, json.dumps(subset, indent=2))
            except (ValueError, OSError) as error:
                annotate(name, str(error))
    root = Path('runs/wokwi')
    if not root.exists():
        annotate('hardening', 'No runs/wokwi directory was produced')
        return
    logs = sorted(root.rglob('*.log'), key=lambda p: p.stat().st_mtime, reverse=True)
    annotate('hardening progress', '\n'.join(str(p) for p in logs[:15]))
    for p in root.glob('*/openroad-globalplacement.log'):
        lines = p.read_text(errors='replace').splitlines()
        selected = [line for line in lines if re.search(r'area:|[Uu]tilization|[Dd]ensity|GPL-030', line)]
        annotate('placement area', '\n'.join(selected))
    failed_names = set()
    for p in logs[:8]:
        text = p.read_text(errors='replace')
        failed_names.update(re.findall(r'\[INFO DPL-0035\]\s+(\S+)',text))
        if p.name == 'openroad-cts.log':
            lines = [line for line in text.splitlines() if re.search(r'CTS-|buffer|area|clock|[Rr]esiz',line)]
            annotate('clock tree metrics', '\n'.join(lines)[:4500]+'\n...\n'+'\n'.join(lines)[-4500:])
    for p in sorted(root.rglob('*.def'), key=lambda p:p.stat().st_mtime, reverse=True)[:2]:
        text = p.read_text(errors='replace')
        found = []
        for name in list(sorted(failed_names))[:15]:
            match = re.search(r'-\s+'+re.escape(name)+r'\s+[^;]+;',text)
            if match: found.append(match[0])
        if found: annotate('unplaced instance types', str(p)+'\n'+'\n'.join(found))
    chosen = []
    for p in logs:
        text = p.read_text(errors='replace')[-100000:]
        if re.search(r'error|failed|fatal|not found|does not exist|unmapped', text, re.I):
            lines = text.splitlines()
            indices = set()
            for i, line in enumerate(lines):
                if re.search(r'error|failed|fatal|not found|does not exist|unmapped', line, re.I):
                    indices.update(range(max(0,i-2), min(len(lines),i+4)))
            chosen.append((p, '\n'.join(lines[i] for i in sorted(indices))))
            if len(chosen) == 6:
                break
    if not chosen:
        chosen = [(p,p.read_text(errors='replace')[-8000:]) for p in logs[:3]]
    for p, text in chosen:
        annotate(str(p), text)


if __name__ == '__main__':
    main()
