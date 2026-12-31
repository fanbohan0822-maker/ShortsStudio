"""Offline voice, captions and frame-accurate episode assembly."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import build
from planner import validate_frames
from production import batch_folder, plan


def dialogue_lines(shot):
    for kind in ('dialogue', 'narration'):
        for raw in shot[kind].splitlines():
            text = raw.strip()
            if kind == 'dialogue':
                text = re.sub(r'^[\w .·-]{1,30}[:：]\s*', '', text).strip()
            if text:
                yield text


def execute(args, folder, message):
    try:
        subprocess.run(args, cwd=folder, capture_output=True, check=True, timeout=720,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (subprocess.SubprocessError, OSError) as exc:
        raise ValueError(message) from exc


def finish(root, season, eid, language='auto'):
    if language not in ('auto','en','zh'):
        raise ValueError('请选择自动、中文或英语配音')
    nodes = plan(season, eid)
    folder = batch_folder(root/season['id']/eid,nodes)
    index = next(i for i,e in enumerate(season['episodes']) if e['id']==eid)
    shots = season['draft']['items'][index]['shots']
    validate_frames(sum(s['frames'] for s in shots))
    scripts = season['scripts'][eid]['shots']
    clips = [folder/'output'/'clips'/(row['key'].replace('/','_')+'.mp4') for row in nodes['clips']]
    for i, clip in enumerate(clips,1):
        if not clip.is_file() or not clip.stat().st_size:
            raise ValueError(f'镜头 {i} 尚未取回，请在 M8 下载镜头视频')
    if not build.ff:
        raise ValueError('缺少 FFmpeg')
    exports = root/season['id']/eid/'finished'
    exports.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=exports) as temp:
        work = Path(temp)
        lines = []
        groups = []
        shot_rows = []
        for i,(shot,design,clip) in enumerate(zip(shots,scripts,clips)):
            duration = shot['frames']/30
            shot_rows.append(f'{clip}|{duration}|100|-')
            group = []
            for text in dialogue_lines(design):
                lang = language
                if lang=='auto':
                    lang = 'zh' if re.search(r'[\u3400-\u9fff]',text) else 'en'
                item = dict(text=text, language=lang, wav=f'line{len(lines)}.wav')
                group.append(item)
                lines.append(item)
            groups.append(group)
        if lines:
            job = work/'speech.json'
            job.write_text(json.dumps(lines,ensure_ascii=False), encoding='utf8')
            execute(['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','RemoteSigned',
                     '-File',str(build.base/'voice.ps1'),str(job)], work,
                    '本机语音合成失败，请检查所选语言的 Windows 桌面语音包')
        start_frame = 0
        captions = []
        audio = []
        for i,(shot,group) in enumerate(zip(shots,groups),1):
            seconds = shot['frames']/30
            durations = []
            for line in group:
                with wave.open(str(work/line['wav'])) as wav:
                    durations.append(wav.getnframes()/wav.getframerate())
            speed = max(1, sum(durations)/seconds)
            if speed > 2:
                raise ValueError(f'第 {i} 镜台词过长，请缩短台词或延长镜头')
            cursor = start_frame/30
            start_frame += shot['frames']
            for line,duration in zip(group,durations):
                name = line['wav']
                if speed>1:
                    name='fit-'+name
                    execute([str(build.ff),'-v','error','-i',line['wav'],'-af',f'atempo={speed}',name],
                            work,'配音时长适配失败')
                end = min(start_frame/30,cursor+duration/speed)
                captions.append([cursor,end,line['text']])
                audio.append(f'{name}|{cursor}|0')
                cursor=end
        for name,rows in [('shots.txt',shot_rows),('audio.txt',audio)]:
            (work/name).write_text('\n'.join(rows),encoding='utf8')
        (work/'captions.json').write_text(json.dumps(captions),encoding='utf8')
        execute([sys.executable,'-X','utf8',str(build.base/'build.py'),str(work)],work,'成片编码失败，请检查镜头文件和 FFmpeg')
        render=next((work/'renders').iterdir())
        (render/'English.srt').rename(render/'Captions.srt')
        target=exports/(render.name+'-'+work.name)
        render.rename(target)
        return dict(movie=str(target/'Short.mp4'),subtitles=str(target/'Captions.srt'),frames=start_frame)
