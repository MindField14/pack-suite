# -*- coding: utf-8 -*-
"""从视频里截几帧，给出带时间戳的联系表与 frames.json，供视频文案专线使用。

用法：
    python video_frames.py 视频.mp4 --count 6 --out 目录
    python video_frames.py 视频.mp4 --count 5 --start 2 --end 18 --out 目录

只依赖 ffmpeg / ffprobe（PATH 上）与 Pillow；不需要 OpenCV。
输出：
    frame_01.jpg ...        按时间顺序的帧，文件名不带时间戳，时间写在 json 里
    contact.jpg             联系表，每格标序号、时间、与前一帧是否近似
    frames.json             视频元信息 + 每帧时间/文件/相邻帧差异

设计要点（2026-12-05）：
- 均匀采样时避开头尾各 5%：片头片尾常是黑帧或台标，截到就白费一帧。
- 相邻帧做 64×64 灰度差，`same_as_prev=true` 的两帧多半是同一个镜头；
  写文案时只挑一帧落句，不要为两帧写同一句话。
- 这一步只产出**证据**，不产出文案。看完联系表再选口吻和切入角。
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

SAME_THRESHOLD = 2.5  # 64×64 灰度平均差；低于此值视为同一镜头（实测后可调）


def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise RuntimeError(' '.join(cmd[:3]) + '\n' + (p.stderr or p.stdout)[:1200])
    return p.stdout


def probe(video, ffprobe):
    raw = run([ffprobe, '-v', 'error', '-select_streams', 'v:0',
               '-show_entries', 'stream=width,height,r_frame_rate,nb_frames',
               '-show_entries', 'format=duration', '-of', 'json', video])
    d = json.loads(raw)
    st = (d.get('streams') or [{}])[0]
    dur = float((d.get('format') or {}).get('duration') or 0)
    fps = st.get('r_frame_rate') or '0/1'
    try:
        a, b = fps.split('/')
        fps_val = round(float(a) / float(b), 3) if float(b) else 0
    except Exception:
        fps_val = 0
    return {
        'duration': round(dur, 3),
        'width': int(st.get('width') or 0),
        'height': int(st.get('height') or 0),
        'fps': fps_val,
        'frames_in_stream': int(st.get('nb_frames') or 0),
    }


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def font(size):
    for p in (r'C:\Windows\Fonts\msyh.ttc', r'C:\Windows\Fonts\simhei.ttf',
              '/System/Library/Fonts/PingFang.ttc', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if os.path.isfile(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def thumbnail(path, max_w, max_h):
    im = Image.open(path).convert('RGB')
    im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    return im


def diff_score(a, b):
    """相邻帧的 64×64 灰度平均差；0=同一画面，越大越像切了一个镜头。"""
    x = thumbnail(a, 64, 64).convert('L')
    y = thumbnail(b, 64, 64).convert('L')
    if x.size != y.size:
        y = y.resize(x.size)
    return round(ImageStat.Stat(ImageChops.difference(x, y)).mean[0], 2)


def build_sheet(frames, out, cols=3, cell_w=320, cell_h=420):
    n = len(frames)
    rows = math.ceil(n / cols)
    bar = 26
    sheet = Image.new('RGB', (cols * cell_w, rows * (cell_h + bar)), (238, 238, 238))
    draw = ImageDraw.Draw(sheet)
    f = font(15)
    for k, fr in enumerate(frames):
        im = thumbnail(os.path.join(out, fr['file']), cell_w - 12, cell_h - 12)
        x0 = (k % cols) * cell_w + (cell_w - im.width) // 2
        y0 = (k // cols) * (cell_h + bar) + (cell_h - im.height) // 2
        sheet.paste(im, (x0, y0))
        bx = (k % cols) * cell_w
        by = (k // cols) * (cell_h + bar) + cell_h
        draw.rectangle([bx, by, bx + cell_w, by + bar], fill=(28, 28, 28))
        flag = '  ≈同镜头' if fr.get('same_as_prev') else ''
        label = f"{fr['i']:02d}  t={fr['t']:.1f}s{flag}"
        draw.text((bx + 8, by + 4), label, font=f, fill=(255, 255, 255))
    path = os.path.join(out, 'contact.jpg')
    sheet.save(path, quality=90)
    return path


def main():
    ap = argparse.ArgumentParser(description='截视频帧并生成联系表与 frames.json')
    ap.add_argument('video')
    ap.add_argument('--count', type=int, default=6, help='截几帧，默认 6；建议 3–8')
    ap.add_argument('--out', default=None, help='输出目录，默认与视频同名的 _frames 目录')
    ap.add_argument('--start', type=float, default=None, help='只在这个区间截（秒）')
    ap.add_argument('--end', type=float, default=None, help='只在这个区间截（秒）')
    ap.add_argument('--cols', type=int, default=3, help='联系表列数，默认 3')
    ap.add_argument('--force', action='store_true', help='输出目录非空时允许覆盖同名帧')
    a = ap.parse_args()

    ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not ffmpeg or not ffprobe:
        print('找不到 ffmpeg / ffprobe。先装 FFmpeg 并确认它在 PATH 上。', file=sys.stderr)
        return 2
    if not os.path.isfile(a.video):
        print(f'视频不存在：{a.video}', file=sys.stderr)
        return 2
    if a.count < 2:
        print('--count 至少 2：一帧看不出顺序，写不了视频文案。', file=sys.stderr)
        return 2

    meta = probe(a.video, ffprobe)
    if meta['duration'] <= 0:
        print('ffprobe 没读出时长，可能是无效视频或只有音频流。', file=sys.stderr)
        return 2
    out = a.out or (os.path.splitext(a.video)[0] + '_frames')
    os.makedirs(out, exist_ok=True)
    existing = [f for f in os.listdir(out) if f.startswith('frame_') and f.endswith('.jpg')]
    if existing and not a.force:
        print(f'输出目录已有 {len(existing)} 个 frame_*.jpg；加 --force 才会覆盖。', file=sys.stderr)
        return 2

    start = 0.05 * meta['duration'] if a.start is None else max(0.0, a.start)
    end = 0.95 * meta['duration'] if a.end is None else min(meta['duration'], a.end)
    if end <= start:
        print(f'区间无效：start={start} end={end}', file=sys.stderr)
        return 2

    frames = []
    for i in range(a.count):
        t = start + (end - start) * (i + 0.5) / a.count
        name = f'frame_{i + 1:02d}.jpg'
        path = os.path.join(out, name)
        run([ffmpeg, '-v', 'error', '-y', '-ss', f'{t:.3f}', '-i', a.video,
             '-frames:v', '1', '-q:v', '2', path])
        if not os.path.isfile(path):
            raise RuntimeError(f'第 {i + 1} 帧没能截出来：t={t:.3f}s')
        frames.append({'i': i + 1, 't': round(t, 3), 'file': name})

    for i, fr in enumerate(frames):
        if i == 0:
            fr['scene_diff'] = None
            fr['same_as_prev'] = False
        else:
            p = os.path.join(out, frames[i - 1]['file'])
            q = os.path.join(out, fr['file'])
            d = diff_score(p, q)
            fr['scene_diff'] = d
            fr['same_as_prev'] = d < SAME_THRESHOLD

    sheet = build_sheet(frames, out, cols=a.cols)
    meta.update({
        'video': os.path.abspath(a.video),
        'sha256': sha256(a.video),
        'sampled': {'count': a.count, 'start': round(start, 3), 'end': round(end, 3)},
        'same_threshold': SAME_THRESHOLD,
        'frames': frames,
        'contact_sheet': os.path.basename(sheet),
    })
    data_path = os.path.join(out, 'frames.json')
    with open(data_path, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    same = [x['i'] for x in frames if x['same_as_prev']]
    print(f"视频：{os.path.basename(a.video)}  {meta['duration']}s  "
          f"{meta['width']}x{meta['height']}  {meta['fps']}fps")
    print(f'截帧：{a.count} 张，区间 {start:.1f}s–{end:.1f}s')
    print(f'联系表：{sheet}')
    print(f'元数据：{data_path}')
    if same:
        print(f'注意：第 {same} 帧与前一帧几乎相同（同一镜头），写文案时只挑一帧落句。')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except RuntimeError as e:
        print(f'截帧失败：{e}', file=sys.stderr)
        sys.exit(1)
