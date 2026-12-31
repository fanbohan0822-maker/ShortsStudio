from pathlib import Path
from planner import validate_frames
import json
import shutil
import sys,subprocess as sp,datetime,os
base=Path(__file__).resolve().parent
ff=base/'bin/ffmpeg.exe'
if not ff.is_file():
    ff = shutil.which('ffmpeg')
def rows(name):
    for line in Path(name).read_text(encoding='utf-8-sig').splitlines():
        if line.strip() and not line.lstrip().startswith('#'):
            yield [s.strip() for s in line.split('|')]
def stamp(t):
    s,ms=divmod(round(t*1000),1000)
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02},{ms:03}'
def main():
    folder=base/sys.argv[1]
    os.chdir(folder)
    shots=list(rows('shots.txt')); sounds=list(rows('audio.txt'))
    missing=[r[0] for r in shots+sounds if not Path(r[0]).is_file()]
    if missing: raise ValueError('缺少素材 '+', '.join(missing))
    if not shots: raise ValueError('请先填写 shots.txt')
    if not ff: raise FileNotFoundError('请将 FFmpeg 放在 bin/ffmpeg.exe 或加入 PATH')
    args=[str(ff),'-hide_banner','-loglevel','error','-stats','-n','-filter_complex_threads','3']
    graph=[]; total=0
    for i,(file,dur,zoom,flash) in enumerate(shots):
        n=round(float(dur)*30); z=float(zoom)/100
        if n<1 or not 1<=z<=2 or flash not in ('in','out','black','-'): raise ValueError('请检查镜头 '+file)
        args+=['-i',file]
        if Path(file).suffix.lower() in ('.jpg','.png','.jpeg','.webp'):
            vf=f"scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,format=yuv444p,zoompan=z='1+{z-1}*on/{max(n-1,1)}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={n}:s=1080x1920:fps=30"
        else:
            vf=f'fps=30,trim=end_frame={n},scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,tpad=stop_mode=clone:stop={n},trim=end_frame={n}'
        if flash=='out': vf+=f',fade=out:s={max(0,n-3)}:n=3:c=white'
        if flash=='in': vf+=',fade=in:s=0:n=3:c=white'
        if flash=='black': vf+=f',fade=out:s={max(0,n-36)}:n=35'
        graph.append(f'[{i}:v]{vf},format=yuv420p,setsar=1,setpts=N/(30*TB)[v{i}]')
        total+=n
    validate_frames(total)
    length=total/30
    captions=[]
    structured = Path('captions.json')
    lines = json.loads(structured.read_text(encoding='utf8')) if structured.exists() else rows('lines.txt')
    for j,(start,end,words) in enumerate(lines,1):
        a,b=float(start),float(end)
        if not 0<=a<b<=length: raise ValueError('字幕时间越界 '+words)
        captions.extend([str(j),stamp(a)+' --> '+stamp(b),words if structured.exists() else words.replace('/','\n'),''])
    out=Path('renders')/datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    out.mkdir(parents=True)
    srt=out/'English.srt'
    srt.write_text('\n'.join(captions),encoding='utf-8')
    vf=''.join(f'[v{i}]' for i in range(len(shots)))+f'concat=n={len(shots)}:v=1:a=0'
    if captions: vf+=f",subtitles={srt.as_posix()}:force_style='FontName=Arial,FontSize=11,Bold=1,Outline=0.8,Shadow=0,MarginV=77,Alignment=2'"
    graph.append(vf+'[video]')
    for j,(file,start,gain) in enumerate(sounds):
        args+=['-i',file]
        delay=round(float(start)*1000)
        graph.append(f'[{len(shots)+j}:a]aresample=48000,aformat=channel_layouts=stereo,volume={float(gain)}dB,adelay={delay}:all=1[a{j}]')
    if sounds:
        graph.append(''.join(f'[a{i}]' for i in range(len(sounds)))+f'amix=inputs={len(sounds)}:normalize=0,apad=whole_dur={length},atrim=duration={length},alimiter=limit=0.82:level=0:latency=1[audio]')
    args+=['-filter_complex',';'.join(graph),'-map','[video]']
    if sounds: args+=['-map','[audio]','-c:a','aac','-b:a','192k']
    tmp=out/'rendering.mp4'
    args+=['-t',str(length),'-c:v','libx264','-threads','6','-crf','17','-preset','veryfast','-r','30','-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)]
    sp.run(args,check=True,timeout=max(120,length*10))
    progress=sp.check_output([ff,'-v','error','-progress','pipe:1','-i',str(tmp),
                              '-map','0:v:0','-c','copy','-f','null','-'],timeout=60,text=True)
    actual=[int(line.split('=')[1]) for line in progress.splitlines() if line.startswith('frame=')][-1]
    validate_frames(actual)
    if actual != total:
        raise ValueError(f'成片 {actual} 帧与计划 {total} 帧不一致')
    tmp.rename(out/'Short.mp4')
    print('已导出', (out/'Short.mp4').resolve(),length,'秒')
if __name__=='__main__':
    try: main()
    except Exception as e:
        print('未完成，请检查素材及时间表。',str(e)[:240])
        sys.exit(1)
